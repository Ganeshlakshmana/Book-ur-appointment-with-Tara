import type { ConversationMessage, Clinic } from '@/types';

const PY_BACKEND_URL = 'http://127.0.0.1:8000';

async function fetchFromBackend<T = unknown>(path: string, options: RequestInit = {}): Promise<T> {
  const res = await fetch(`${PY_BACKEND_URL}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });
  if (!res.ok) {
    if (res.status === 404) return null as unknown as T;
    const text = await res.text();
    throw new Error(`Python backend error on ${path}: ${res.status} ${text}`);
  }
  return res.json() as Promise<T>;
}

// ── Clinics ────────────────────────────────────────────────────────────────

export async function getClinicByUsername(username: string): Promise<(Clinic & { password_hash: string }) | null> {
  return fetchFromBackend<(Clinic & { password_hash: string }) | null>(`/api/internal/clinics/by-username/${encodeURIComponent(username)}`);
}

export async function getClinicById(id: string): Promise<Clinic | null> {
  return fetchFromBackend<Clinic | null>(`/api/internal/clinics/${id}`);
}

export async function updateClinicSettings(id: string, fields: Record<string, unknown>) {
  await fetchFromBackend('/api/settings', {
    method: 'PATCH',
    headers: { 'x-clinic-id': id },
    body: JSON.stringify(fields),
  });
}

export async function updateClinicPassword(id: string, newHash: string) {
  // Directly post hash to internal clinic update
  await fetchFromBackend(`/api/internal/clinics/${id}/password`, {
    method: 'POST',
    body: JSON.stringify({ password_hash: newHash }),
  });
}

export async function getClinicForCall(callSid: string): Promise<Clinic | null> {
  return fetchFromBackend<Clinic | null>(`/api/internal/calls/${callSid}/clinic`);
}

// ── Calls ──────────────────────────────────────────────────────────────────

export async function createCall(callSid: string, fromNumber: string | null, clinicId?: string) {
  await fetchFromBackend('/api/internal/calls', {
    method: 'POST',
    body: JSON.stringify({ call_sid: callSid, from_number: fromNumber, clinic_id: clinicId }),
  });
}

export async function getConversation(callSid: string): Promise<ConversationMessage[]> {
  return fetchFromBackend<ConversationMessage[]>(`/api/internal/calls/${callSid}/conversation`);
}

export async function saveConversation(callSid: string, conversation: ConversationMessage[]) {
  await fetchFromBackend(`/api/internal/calls/${callSid}/conversation`, {
    method: 'POST',
    body: JSON.stringify({ conversation }),
  });
}

export async function endCall(callSid: string, reason: string) {
  await fetchFromBackend(`/api/internal/calls/${callSid}/end`, {
    method: 'POST',
    body: JSON.stringify({ reason }),
  });
}

// ── Appointments ───────────────────────────────────────────────────────────

export async function insertAppointment(args: {
  call_sid: string | null;
  clinic_id: string;
  patient_name: string;
  patient_phone: string;
  start_time: string;
  end_time: string;
  calendar_event_id: string;
}) {
  return fetchFromBackend<Record<string, unknown>>('/api/internal/appointments', {
    method: 'POST',
    body: JSON.stringify(args),
  });
}

export async function getAppointmentById(id: string, clinicId: string) {
  return fetchFromBackend(`/api/internal/appointments/${id}`, {
    headers: { 'x-clinic-id': clinicId },
  });
}

export async function cancelAppointment(id: string, clinicId: string) {
  await fetchFromBackend(`/api/internal/appointments/${id}/cancel`, {
    method: 'POST',
    headers: { 'x-clinic-id': clinicId },
  });
}

export async function rescheduleAppointment(id: string, clinicId: string, startTime: string, endTime: string, calendarEventId: string) {
  await fetchFromBackend(`/api/internal/appointments/${id}/reschedule`, {
    method: 'POST',
    headers: { 'x-clinic-id': clinicId },
    body: JSON.stringify({ start_time: startTime, end_time: endTime, calendar_event_id: calendarEventId }),
  });
}

export async function listAppointments(clinicId: string): Promise<Record<string, unknown>[]> {
  return fetchFromBackend<Record<string, unknown>[]>('/api/appointments', {
    headers: { 'x-clinic-id': clinicId },
  }) ?? [];
}

// ── Patients ───────────────────────────────────────────────────────────────

export async function listPatients(clinicId: string): Promise<Record<string, unknown>[]> {
  return fetchFromBackend<Record<string, unknown>[]>('/api/patients', {
    headers: { 'x-clinic-id': clinicId },
  }) ?? [];
}

export async function updatePatient(id: string, clinicId: string, fields: { name?: string; email?: string | null; notes?: string | null }) {
  await fetchFromBackend(`/api/patients/${id}`, {
    method: 'PATCH',
    headers: { 'x-clinic-id': clinicId },
    body: JSON.stringify(fields),
  });
}

export async function deletePatient(id: string, clinicId: string) {
  await fetchFromBackend(`/api/patients/${id}`, {
    method: 'DELETE',
    headers: { 'x-clinic-id': clinicId },
  });
}

export async function insertPatient(args: {
  clinic_id: string;
  name: string;
  phone: string;
  email?: string | null;
  notes?: string | null;
}) {
  return fetchFromBackend('/api/patients', {
    method: 'POST',
    headers: { 'x-clinic-id': args.clinic_id },
    body: JSON.stringify(args),
  });
}

export async function getDashboardStats(clinicId: string): Promise<Record<string, unknown>> {
  return fetchFromBackend<Record<string, unknown>>(`/api/internal/stats/${clinicId}`) ?? {};
}
