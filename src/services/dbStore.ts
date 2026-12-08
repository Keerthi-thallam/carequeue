import { Appointment, AppointmentStatus, Provider, QueueStats, Service, TimeSlot } from '../types';
import { getTodayDateString, getTomorrowDateString } from '../data/mockData';

const API_URL = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
  });

  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(body?.detail || `Request failed with status ${response.status}`);
  }

  return response.json() as Promise<T>;
}

const providerMap = (provider: any): Provider => ({
  id: provider.id,
  name: provider.name,
  specialty: provider.specialty,
  department: provider.department,
  roomNumber: provider.room_number,
  avatarUrl: provider.avatar_url,
  availableDays: provider.available_days || [],
});

const serviceMap = (service: any): Service => ({
  id: service.id,
  providerId: service.provider_id,
  title: service.title,
  durationMinutes: service.duration_minutes,
  price: Number(service.price),
  description: service.description,
});

const slotMap = (slot: any): TimeSlot => ({
  id: slot.id,
  providerId: slot.provider_id,
  date: slot.slot_date,
  startTime: String(slot.start_time).slice(0, 5),
  endTime: String(slot.end_time).slice(0, 5),
  isBooked: Boolean(slot.is_booked),
});

const appointmentMap = (appointment: any): Appointment => ({
  id: appointment.id,
  tokenNumber: appointment.token_number,
  patientName: appointment.patient_name,
  patientPhone: appointment.patient_phone,
  patientEmail: appointment.patient_email,
  providerId: appointment.provider_id,
  serviceId: appointment.service_id,
  slotId: appointment.slot_id,
  date: appointment.appointment_date,
  time: String(appointment.time).slice(0, 5),
  status: appointment.status,
  checkInTime: appointment.check_in_time,
  notes: appointment.notes,
  createdAt: appointment.created_at,
});

class CareQueueApiStore {
  async getProviders(): Promise<Provider[]> {
    const data = await request<any[]>('/api/providers');
    return data.map(providerMap);
  }

  async getServices(providerId?: number): Promise<Service[]> {
    const query = providerId ? `?provider_id=${providerId}` : '';
    const data = await request<any[]>(`/api/services${query}`);
    return data.map(serviceMap);
  }

  async getSlots(providerId?: number, date?: string): Promise<TimeSlot[]> {
    const [providerData, dates] = await Promise.all([
      providerId ? Promise.resolve([{ id: providerId }]) : this.getProviders(),
      Promise.resolve(date ? [date] : [getTodayDateString(), getTomorrowDateString()]),
    ]);
    const slotGroups = await Promise.all(
      providerData.flatMap((provider) =>
        dates.map((selectedDate) =>
          request<any[]>(`/api/slots?provider_id=${provider.id}&slot_date=${selectedDate}`)
        )
      )
    );
    return slotGroups.flat().map(slotMap);
  }

  async getAppointments(date?: string): Promise<Appointment[]> {
    const query = date ? `?appointment_date=${date}` : '';
    const data = await request<any[]>(`/api/appointments${query}`);
    return data.map(appointmentMap);
  }

  async bookAppointment(params: {
    patientName: string;
    patientPhone: string;
    patientEmail: string;
    providerId: number;
    serviceId: number;
    slotId: number;
    notes?: string;
  }): Promise<{ success: boolean; appointment?: Appointment; error?: string }> {
    try {
      const data = await request<any>('/api/appointments', {
        method: 'POST',
        body: JSON.stringify({
          patient_name: params.patientName,
          patient_phone: params.patientPhone,
          patient_email: params.patientEmail,
          provider_id: params.providerId,
          service_id: params.serviceId,
          slot_id: params.slotId,
          notes: params.notes,
        }),
      });
      return {
        success: true,
        appointment: {
          id: data.id,
          tokenNumber: data.token_number,
          patientName: params.patientName,
          patientPhone: params.patientPhone,
          patientEmail: params.patientEmail,
          providerId: data.provider_id,
          serviceId: data.service_id,
          slotId: data.slot_id,
          date: String(data.appointment_date).slice(0, 10),
          time: String(data.time).slice(0, 5),
          status: data.status,
          notes: params.notes,
          createdAt: new Date().toISOString(),
        },
      };
    } catch (error) {
      return { success: false, error: error instanceof Error ? error.message : 'Booking failed.' };
    }
  }

  async updateAppointmentStatus(appointmentId: number, status: AppointmentStatus): Promise<boolean> {
    try {
      await request(`/api/appointments/${appointmentId}/status?status=${status}`, {
        method: 'PATCH',
      });
      return true;
    } catch {
      return false;
    }
  }

  async callNextPatient(appointments: Appointment[]): Promise<{ success: boolean; appointment?: Appointment; message: string }> {
    const nextPatient = appointments.find((appointment) => appointment.status === 'checked_in');
    if (!nextPatient) {
      return { success: false, message: 'No patients are currently waiting in the checked-in queue.' };
    }

    const current = appointments.find((appointment) => appointment.status === 'in_consultation');
    if (current) {
      await this.updateAppointmentStatus(current.id, 'completed');
    }
    const updated = await this.updateAppointmentStatus(nextPatient.id, 'in_consultation');
    if (!updated) {
      return { success: false, message: 'Unable to call the next patient.' };
    }
    return {
      success: true,
      appointment: { ...nextPatient, status: 'in_consultation' },
      message: `Token ${nextPatient.tokenNumber} called into consultation.`,
    };
  }

  getQueueStats(appointments: Appointment[]): QueueStats {
    const today = new Date().toISOString().slice(0, 10);
    const todayAppointments = appointments.filter(
      (appointment) => appointment.date === today && appointment.status !== 'cancelled'
    );
    return {
      totalToday: todayAppointments.length,
      checkedInWaiting: todayAppointments.filter((appointment) => appointment.status === 'checked_in').length,
      currentlyServing: todayAppointments.filter((appointment) => appointment.status === 'in_consultation').length,
      completedToday: todayAppointments.filter((appointment) => appointment.status === 'completed').length,
      avgWaitMinutes: 14,
    };
  }

  getCurrentPatient(appointments: Appointment[]): Appointment | null {
    return appointments.find((appointment) => appointment.status === 'in_consultation') || null;
  }

  getNextInQueue(appointments: Appointment[]): Appointment | null {
    return appointments.find((appointment) => appointment.status === 'checked_in') || null;
  }
}

export const dbStore = new CareQueueApiStore();
