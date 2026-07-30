import { NextRequest, NextResponse } from 'next/server';
import { getClinicId } from '@/lib/auth';
import { updatePatient, deletePatient } from '@/lib/db';

// Next.js 15: params is a Promise — must be awaited
type RouteParams = { params: Promise<{ id: string }> };

export async function PATCH(req: NextRequest, { params }: RouteParams) {
  const clinicId = await getClinicId(req);
  if (!clinicId) return NextResponse.json({ error: 'Unauthorized' }, { status: 401 });

  const { id } = await params;
  const body = await req.json();
  const fields: { name?: string; email?: string | null; notes?: string | null } = {};
  if (body.name  !== undefined) fields.name  = body.name.trim();
  if (body.email !== undefined) fields.email = body.email?.trim() || null;
  if (body.notes !== undefined) fields.notes = body.notes?.trim() || null;

  if (Object.keys(fields).length === 0) {
    return NextResponse.json({ error: 'Nothing to update' }, { status: 400 });
  }

  try {
    await updatePatient(id, clinicId, fields);
    return NextResponse.json({ success: true });
  } catch (e: unknown) {
    return NextResponse.json({ error: (e as Error).message }, { status: 500 });
  }
}

export async function DELETE(req: NextRequest, { params }: RouteParams) {
  const clinicId = await getClinicId(req);
  if (!clinicId) return NextResponse.json({ error: 'Unauthorized' }, { status: 401 });

  const { id } = await params;
  try {
    await deletePatient(id, clinicId);
    return NextResponse.json({ success: true });
  } catch (e: unknown) {
    return NextResponse.json({ error: (e as Error).message }, { status: 500 });
  }
}
