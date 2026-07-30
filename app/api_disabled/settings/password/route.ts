import { NextRequest } from 'next/server';
import bcrypt from 'bcryptjs';
import { getClinicById, updateClinicPassword } from '@/lib/db';
import { getClinicId } from '@/lib/auth';

/** The internal clinic record also carries password_hash (not on the public Clinic type). */
interface ClinicWithPassword {
  id: string;
  password_hash: string;
}

export async function POST(req: NextRequest) {
  try {
    const clinicId = await getClinicId(req);
    if (!clinicId) return Response.json({ error: 'Unauthorized' }, { status: 401 });

    const { currentPassword, newPassword } = await req.json();
    if (!currentPassword || !newPassword) {
      return Response.json({ error: 'Missing fields' }, { status: 400 });
    }
    if (newPassword.length < 8) {
      return Response.json({ error: 'New password must be at least 8 characters' }, { status: 400 });
    }

    // The Python backend includes password_hash in the internal clinic record
    const clinic = await getClinicById(clinicId) as unknown as ClinicWithPassword | null;
    if (!clinic) return Response.json({ error: 'Clinic not found' }, { status: 404 });

    const match = await bcrypt.compare(currentPassword, clinic.password_hash);
    if (!match) return Response.json({ error: 'Current password is incorrect' }, { status: 401 });

    const newHash = await bcrypt.hash(newPassword, 12);
    await updateClinicPassword(clinicId, newHash);

    return Response.json({ success: true });
  } catch (err: unknown) {
    console.error('password change error:', err);
    return Response.json({ error: (err as Error).message }, { status: 500 });
  }
}
