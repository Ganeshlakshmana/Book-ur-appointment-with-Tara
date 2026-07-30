import { NextRequest } from 'next/server';
import { DateTime } from 'luxon';
import { getCalendarClient } from '@/lib/google';
import { getAppointmentById, cancelAppointment, rescheduleAppointment, getClinicById } from '@/lib/db';
import { getClinicId } from '@/lib/auth';

const TZ = process.env.CLINIC_TIMEZONE || 'America/New_York';

// Next.js 15: params is a Promise — must be awaited
type RouteParams = { params: Promise<{ id: string }> };

export async function PATCH(req: NextRequest, { params }: RouteParams) {
  try {
    const clinicId = await getClinicId(req);
    if (!clinicId) return Response.json({ error: 'Unauthorized' }, { status: 401 });

    const { id } = await params;
    const body = await req.json();
    const { action } = body;

    const appointment = await getAppointmentById(id, clinicId);
    if (!appointment) return Response.json({ error: 'Appointment not found' }, { status: 404 });

    const clinic = await getClinicById(clinicId);
    const calendarId = clinic?.google_calendar_id ?? process.env.GOOGLE_CALENDAR_ID ?? 'primary';
    const cal = getCalendarClient(clinic?.google_refresh_token ?? undefined);

    const appt = appointment as Record<string, unknown>;

    if (action === 'cancel') {
      const calEventId = appt.calendar_event_id as string | undefined;
      if (calEventId) {
        try {
          await cal.events.delete({ calendarId, eventId: calEventId });
        } catch {
          // event may already be gone
        }
      }
      await cancelAppointment(id, clinicId);
      return Response.json({ success: true });
    }

    if (action === 'reschedule') {
      const { start_time } = body as { start_time?: string };
      if (!start_time) return Response.json({ error: 'Missing start_time' }, { status: 400 });

      const start = DateTime.fromISO(start_time, { zone: TZ });
      if (!start.isValid) return Response.json({ error: 'Invalid start_time' }, { status: 400 });
      if (start < DateTime.now()) return Response.json({ error: 'Cannot book in the past' }, { status: 400 });
      if (start.hour < 9 || start.hour >= 17) return Response.json({ error: 'Outside business hours' }, { status: 400 });

      const end = start.plus({ minutes: 30 });
      const existingEventId = appt.calendar_event_id as string | undefined;
      let newEventId: string | undefined = existingEventId;

      if (existingEventId) {
        try {
          const updated = await cal.events.patch({
            calendarId,
            eventId: existingEventId,
            requestBody: {
              start: { dateTime: start.toISO()!, timeZone: TZ },
              end: { dateTime: end.toISO()!, timeZone: TZ },
            },
          });
          newEventId = updated.data.id ?? newEventId;
        } catch {
          // If patch fails, create a new event
          const patientName = appt.patient_name as string;
          const newEvent = await cal.events.insert({
            calendarId,
            requestBody: {
              summary: `${patientName} — Dental Appointment`,
              start: { dateTime: start.toISO()!, timeZone: TZ },
              end: { dateTime: end.toISO()!, timeZone: TZ },
            },
          });
          newEventId = newEvent.data.id ?? newEventId;
        }
      }

      await rescheduleAppointment(id, clinicId, start.toISO()!, end.toISO()!, newEventId ?? '');
      return Response.json({ success: true });
    }

    return Response.json({ error: 'Invalid action' }, { status: 400 });
  } catch (err: unknown) {
    console.error('appointment patch error:', err);
    return Response.json({ error: (err as Error).message }, { status: 500 });
  }
}
