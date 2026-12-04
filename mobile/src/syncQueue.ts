import * as SecureStore from 'expo-secure-store';
import { QueuedControl } from './domain';

const queueKey = 'mobi501.control.queue.v1';

export async function loadControlQueue(): Promise<QueuedControl[]> {
  const saved = await SecureStore.getItemAsync(queueKey);
  if (!saved) return [];
  try {
    const parsed = JSON.parse(saved);
    return Array.isArray(parsed) ? parsed as QueuedControl[] : [];
  } catch {
    return [];
  }
}

export async function saveControlQueue(queue: QueuedControl[]): Promise<void> {
  await SecureStore.setItemAsync(queueKey, JSON.stringify(queue));
}
