import { ControlDraft, QueuedControl } from './domain';

export function createQueuedControl(draft: ControlDraft): QueuedControl {
  return {
    ...draft,
    id: `demo-${Date.now()}-${Math.floor(Math.random() * 1000)}`,
    createdAt: new Date().toISOString(),
    syncState: 'pending',
  };
}

// This only demonstrates the future acknowledgement state. It never calls an API.
export function simulateAcknowledgement(control: QueuedControl): QueuedControl {
  return { ...control, syncState: 'demo_accepted' };
}

export function formatControlDate(value: string): string {
  return new Date(value).toLocaleString('fr-FR', {
    day: '2-digit',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}
