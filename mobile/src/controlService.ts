import { requestControlAgentJson } from './authService';
import { QueuedControl } from './domain';

type PushResult = {
  client_id: string | null;
  status: 'ACCEPTED' | 'DUPLICATE' | 'CONFLICT' | 'REJECTED';
  inspection_id: string | null;
  reason_code: string | null;
};

function toSyncItem(control: QueuedControl) {
  if (!control.vehicle.qrToken || !control.driver.qrToken) {
    throw new Error('Ce contrôle provient de la démonstration et ne contient pas de QR signé.');
  }
  if (!control.location) throw new Error('La position GPS est requise avant l’envoi de ce contrôle.');
  return {
    client_id: control.id,
    vehicle_token: control.vehicle.qrToken,
    driver_token: control.driver.qrToken,
    inspected_at: control.createdAt,
    location: { type: 'Point', coordinates: [control.location.longitude, control.location.latitude] },
  };
}

export async function pushControl(control: QueuedControl): Promise<PushResult> {
  return (await requestControlAgentJson<{ results: PushResult[] }>('sync/push/', {
    method: 'POST',
    body: JSON.stringify({ items: [toSyncItem(control)] }),
  })).results[0];
}
