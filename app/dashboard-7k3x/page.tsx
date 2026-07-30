import { headers } from 'next/headers';
import { DateTime } from 'luxon';
import { listAppointments, getDashboardStats, getClinicById, listPatients } from '@/lib/db';
import DashboardShell from './components/DashboardShell';
import type { AppointmentUI, PatientUI, DashboardData, ClinicSettings, StatsUI } from './types';

export const dynamic = 'force-dynamic';

const TZ = process.env.CLINIC_TIMEZONE || 'America/New_York';

export default async function Dashboard() {
  const clinicId = (await headers()).get('x-clinic-id') ?? '';

  const [rawAppointments, stats, clinic, rawPatients] = await Promise.all([
    listAppointments(clinicId),
    getDashboardStats(clinicId),
    getClinicById(clinicId),
    listPatients(clinicId).catch(() => [] as Record<string, unknown>[]),
  ]);

  const clinicName  = clinic?.clinic_name ?? 'Dental Office';
  const clinicPhone = process.env.TWILIO_PHONE_NUMBER ?? '';

  const appointments: AppointmentUI[] = rawAppointments.map((a) => {
    const dt = DateTime.fromISO(String(a.start_time ?? '')).setZone(TZ);
    return {
      id:           String(a.id ?? ''),
      callSid:      (a.call_sid as string | null) ?? null,
      patientName:  String(a.patient_name ?? ''),
      patientPhone: String(a.patient_phone ?? ''),
      date:         dt.toFormat('yyyy-MM-dd'),
      time:         dt.toFormat('h:mm a'),
      startTime:    String(a.start_time ?? ''),
      status:       String(a.status ?? ''),
      createdAt:    String(a.created_at ?? ''),
    };
  });

  // Build appointment stats per phone number
  const now    = DateTime.now().setZone(TZ);
  const sorted = [...appointments].sort((a, b) => a.startTime.localeCompare(b.startTime));
  const apptStats = new Map<string, { lastVisit: string | null; nextAppointment: string | null; count: number }>();

  for (const a of sorted) {
    const isPast = DateTime.fromISO(a.startTime).setZone(TZ) < now;
    const s = apptStats.get(a.patientPhone) ?? { lastVisit: null, nextAppointment: null, count: 0 };
    s.count++;
    if (isPast) s.lastVisit = a.date;
    else if (!s.nextAppointment) s.nextAppointment = `${a.date} · ${a.time}`;
    apptStats.set(a.patientPhone, s);
  }

  // Build patients list: real DB records first, then anyone from appointments not yet in DB
  const patientsFromDB: PatientUI[] = rawPatients.map((p) => {
    const pStats = apptStats.get(String(p.phone ?? '')) ?? { lastVisit: null, nextAppointment: null, count: 0 };
    return {
      id:               String(p.id ?? ''),
      phone:            String(p.phone ?? ''),
      name:             String(p.name ?? ''),
      email:            (p.email as string | null) ?? null,
      notes:            (p.notes as string | null) ?? null,
      lastVisit:        pStats.lastVisit,
      nextAppointment:  pStats.nextAppointment,
      appointmentCount: pStats.count,
    };
  });

  const knownPhones = new Set(patientsFromDB.map((p) => p.phone));
  const patientsFromAppts: PatientUI[] = [];
  const seen = new Set<string>();
  for (const a of appointments) {
    if (knownPhones.has(a.patientPhone) || seen.has(a.patientPhone)) continue;
    seen.add(a.patientPhone);
    const s = apptStats.get(a.patientPhone)!;
    patientsFromAppts.push({
      id:               a.patientPhone, // fallback id
      phone:            a.patientPhone,
      name:             a.patientName,
      email:            null,
      notes:            null,
      lastVisit:        s.lastVisit,
      nextAppointment:  s.nextAppointment,
      appointmentCount: s.count,
    });
  }

  // The backend may return extended fields not in the public Clinic type
  const clinicRecord = clinic as Record<string, unknown> | null;

  const clinicSettings: ClinicSettings = {
    clinicName:          clinic?.clinic_name                                          ?? 'Dental Office',
    doctorName:          clinic?.doctor_name                                          ?? '',
    address:             (typeof clinicRecord?.address === 'string'            ? clinicRecord.address : null)       ?? process.env.CLINIC_ADDRESS ?? '',
    phone:               (typeof clinicRecord?.phone === 'string'              ? clinicRecord.phone   : null)       ?? clinicPhone,
    timezone:            (typeof clinicRecord?.timezone === 'string'           ? clinicRecord.timezone : null)      ?? TZ,
    greetingText:        (typeof clinicRecord?.greeting_text === 'string'      ? clinicRecord.greeting_text : null) ?? '',
    appointmentLength:   (typeof clinicRecord?.appointment_length === 'number' ? clinicRecord.appointment_length : null) ?? 30,
    openTime:            (typeof clinicRecord?.open_time === 'string'          ? clinicRecord.open_time : null)     ?? '09:00',
    closeTime:           (typeof clinicRecord?.close_time === 'string'         ? clinicRecord.close_time : null)    ?? '17:00',
    calendarEmail:       clinic?.google_calendar_id                                   ?? '',
    calendarConnected:   !!(clinicRecord?.google_refresh_token),
  };


  const data: DashboardData = {
    appointments,
    patients:       [...patientsFromDB, ...patientsFromAppts],
    stats:          stats as unknown as StatsUI,
    clinicName,
    clinicPhone,
    clinicTimezone: TZ,
    clinicId,
    clinicSettings,
  };

  return <DashboardShell data={data} />;
}
