import os
import json
import httpx
from openai import OpenAI
from backend.prompt import get_system_prompt, TOOLS
from backend.db_supabase import get_conversation, save_conversation

# Lazy initialize OpenAI client
_openai_client = None

def get_openai_client() -> OpenAI:
    global _openai_client
    if _openai_client is None:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            raise ValueError("Missing OPENAI_API_KEY")
        _openai_client = OpenAI(api_key=api_key)
    return _openai_client

async def call_tool(name: str, args: dict, call_sid: str, clinic: dict) -> dict:
    base_url = os.getenv("PUBLIC_BASE_URL")
    if not base_url:
        return {"error": "Missing PUBLIC_BASE_URL env var"}
        
    clinic_id = clinic.get("id") if clinic else None
    
    async with httpx.AsyncClient(timeout=8.0) as client:
        if name == "check_availability":
            payload = {**args, "clinic_id": clinic_id}
            res = await client.post(f"{base_url}/api/availability", json=payload)
            return res.json()
        elif name == "book_appointment":
            payload = {**args, "call_sid": call_sid, "clinic_id": clinic_id}
            res = await client.post(f"{base_url}/api/book", json=payload)
            return res.json()
    return {"error": f"unknown tool: {name}"}

async def run_turn(call_sid: str, user_text: str, clinic: dict) -> dict:
    conversation = get_conversation(call_sid)
    
    if len(conversation) == 0:
        clinic_name = clinic.get("clinic_name") if clinic else None
        conversation.append({"role": "system", "content": get_system_prompt(clinic_name)})
        
    conversation.append({"role": "user", "content": user_text})
    
    if len(conversation) > 22:
        conversation = [conversation[0]] + conversation[-20:]
        
    booked_this_turn = False
    safety_counter = 0
    client = get_openai_client()
    
    while safety_counter < 6:
        safety_counter += 1
        print(f"[{call_sid}] step=openai_call turn={safety_counter} messages={len(conversation)}")
        
        # We need to map roles from node to standard openai format (e.g. system, user, assistant, tool)
        # Note: jose/openai library expects tool calls in a specific structure.
        # We can format the history messages for standard OpenAI api.
        openai_messages = []
        for msg in conversation:
            formatted = {
                "role": msg.get("role"),
                "content": msg.get("content")
            }
            if msg.get("tool_calls"):
                formatted["tool_calls"] = msg.get("tool_calls")
            if msg.get("tool_call_id"):
                formatted["tool_call_id"] = msg.get("tool_call_id")
            openai_messages.append(formatted)
            
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=openai_messages,
            tools=TOOLS,
            tool_choice="auto",
            temperature=0.6
        )
        
        choice_msg = completion.choices[0].message
        
        # Save choice message details
        saved_msg = {
            "role": "assistant",
            "content": choice_msg.content
        }
        if choice_msg.tool_calls:
            # Convert tool calls to dict format for storage
            tc_list = []
            for tc in choice_msg.tool_calls:
                tc_list.append({
                    "id": tc.id,
                    "type": tc.type,
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments
                    }
                })
            saved_msg["tool_calls"] = tc_list
            
        conversation.append(saved_msg)
        
        if choice_msg.tool_calls:
            for tc in choice_msg.tool_calls:
                if tc.type != "function":
                    continue
                args = {}
                try:
                    args = json.loads(tc.function.arguments)
                except Exception:
                    args = {}
                    
                print(f"[{call_sid}] step=tool_call name={tc.function.name} args={json.dumps(args)}")
                result = await call_tool(tc.function.name, args, call_sid, clinic)
                print(f"[{call_sid}] step=tool_done name={tc.function.name}")
                
                if tc.function.name == "book_appointment" and result.get("success"):
                    booked_this_turn = True
                    
                conversation.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(result)
                })
            continue
            
        reply = (choice_msg.content or "").strip()
        save_conversation(call_sid, conversation)
        
        lowered = reply.lower()
        import re
        goodbye = bool(re.search(r"goodbye|have a (good|great) day|bye now|take care", lowered))
        should_hangup = booked_this_turn or goodbye
        
        return {"reply": reply, "shouldHangup": should_hangup}
        
    save_conversation(call_sid, conversation)
    return {
        "reply": "I'm having trouble processing that. Let me have someone call you back. Goodbye.",
        "shouldHangup": True
    }
