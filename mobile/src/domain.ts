export type InfractionCode = 'sans_autorisation' | 'surcharge' | 'document_absent';

export type Vehicle = {
  id: string;
  code: string;
  type: 'Tuk-tuk' | 'Cyclo-pousse';
  color: string;
  plate: string;
  zone: string;
};

export type Driver = {
  id: string;
  displayName: string;
  cardNumber: string;
  certificate: 'Valide' | 'À renouveler';
};

export type ControlDraft = {
  vehicle: Vehicle;
  driver: Driver;
  infractions: InfractionCode[];
  note: string;
};

export type QueuedControl = ControlDraft & {
  id: string;
  createdAt: string;
  syncState: 'pending' | 'demo_accepted';
};

export type Screen =
  | 'home'
  | 'scanVehicle'
  | 'scanDriver'
  | 'result'
  | 'newControl'
  | 'queue'
  | 'controlDetail';
