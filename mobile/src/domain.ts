export type InfractionCode = 'sans_autorisation' | 'surcharge' | 'document_absent';

export type Vehicle = {
  id: string;
  code: string;
  type: 'Tuk-tuk' | 'Cyclo-pousse';
  color: string;
  plate: string;
  zone: string;
  qrToken?: string;
};

export type Driver = {
  id: string;
  displayName: string;
  cardNumber: string;
  certificate: 'Valide' | 'À renouveler';
  qrToken?: string;
};

export type ControlDraft = {
  vehicle: Vehicle;
  driver: Driver;
  infractions: InfractionCode[];
  note: string;
  location?: { longitude: number; latitude: number };
};

export type QueuedControl = ControlDraft & {
  id: string;
  createdAt: string;
  syncState: 'pending' | 'accepted' | 'demo_accepted';
  syncError?: string;
};

export type Screen =
  | 'home'
  | 'scanVehicle'
  | 'scanDriver'
  | 'result'
  | 'newControl'
  | 'queue'
  | 'controlDetail';
