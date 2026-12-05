import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, inject, signal } from '@angular/core';
import { ActivatedRoute } from '@angular/router';
import { RouterLink } from '@angular/router';

import {
  catchError,
  concatMap,
  forkJoin,
  finalize,
  firstValueFrom,
  from,
  map,
  Observable,
  of,
  switchMap,
  tap,
} from 'rxjs';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import {
  Assignment,
  AuthorityReport,
  DocumentType,
  DriverProfile,
  OwnerProfile,
  QRCode,
  RegistryDocument,
  RegistryStatus,
  Vehicle,
} from '../../../core/admin/registry-api.models';

type RegistryTab = 'owners' | 'drivers' | 'vehicles' | 'assignments' | 'reports';
type DetailKind = 'owner' | 'driver' | 'vehicle' | 'assignment';
interface RegistryDetail {
  kind: DetailKind;
  id: string;
  title: string;
  fields: Array<{ label: string; value: string }>;
  related: Array<{ title: string; description: string }>;
  status?: RegistryStatus;
  isCompliant?: boolean | null;
}
interface RegistryDocumentDraft {
  id: number;
  type: DocumentType;
  expiresOn: string;
  file: File | null;
  uploaded: boolean;
}

@Component({
  selector: 'app-registry-page',
  imports: [RouterLink],
  templateUrl: './registry-page.html',
  styleUrl: './registry-page.css',
})
export class RegistryPage {
  private readonly api = inject(RegistryApiService);
  private readonly session = inject(AuthSessionService);
  protected readonly reportsOnly = inject(ActivatedRoute).snapshot.data['registryMode'] === 'reports';
  private detailRequestId = 0;
  private qrRequestId = 0;

  protected readonly activeTab = signal<RegistryTab>('owners');
  protected readonly owners = signal<OwnerProfile[]>([]);
  protected readonly drivers = signal<DriverProfile[]>([]);
  protected readonly vehicles = signal<Vehicle[]>([]);
  protected readonly documents = signal<RegistryDocument[]>([]);
  protected readonly detailDocuments = computed(() => {
    const detail = this.detail();
    if (detail?.kind === 'driver') {
      return this.documents().filter((document) => document.driver_id === detail.id);
    }
    if (detail?.kind === 'vehicle') {
      return this.documents().filter((document) => document.vehicle_id === detail.id);
    }
    return [];
  });
  protected readonly vehicleOperatingAuthorization = computed(() => {
    const detail = this.detail();
    if (detail?.kind !== 'vehicle') return null;
    return (
      this.documents()
        .filter(
          (document) =>
            document.vehicle_id === detail.id &&
            (document.type === 'OPERATING_AUTHORIZATION' ||
              document.type === 'OPERATING_PERMIT') &&
            document.status === 'ACTIVE',
        )
        .sort((left, right) => left.expires_on.localeCompare(right.expires_on))
        .at(-1) ?? null
    );
  });
  protected readonly assignments = signal<Assignment[]>([]);
  protected readonly reports = signal<AuthorityReport[]>([]);
  protected readonly loading = signal(true);
  protected readonly pendingId = signal<string | null>(null);
  protected readonly error = signal<string | null>(null);
  protected readonly documentsError = signal<string | null>(null);
  protected readonly notice = signal<string | null>(null);
  protected readonly searchTerm = signal('');
  protected readonly statusFilter = signal('');
  protected readonly currentPage = signal(1);
  protected readonly detail = signal<RegistryDetail | null>(null);
  protected readonly detailLoading = signal(false);
  protected readonly detailError = signal<string | null>(null);
  protected readonly activeQr = signal<QRCode | null>(null);
  protected readonly qrImageUrl = signal<string | null>(null);
  protected readonly qrImageLoading = signal(false);
  protected readonly qrLoading = signal(false);
  protected readonly qrError = signal<string | null>(null);
  protected readonly badgeGenerating = signal(false);
  protected readonly badgeError = signal<string | null>(null);
  protected readonly assignmentFormOpen = signal(false);
  protected readonly ownerFormOpen = signal(false);
  protected readonly driverFormOpen = signal(false);
  protected readonly vehicleFormOpen = signal(false);
  protected readonly personFirstName = signal('');
  protected readonly personLastName = signal('');
  protected readonly personCin = signal('');
  protected readonly personAddress = signal('');
  protected readonly personPhone = signal('');
  protected readonly personPhoto = signal<File | null>(null);
  protected readonly driverDocuments = signal<RegistryDocumentDraft[]>([
    { id: 1, type: 'IDENTITY_CARD', expiresOn: '', file: null, uploaded: false },
  ]);
  protected readonly driverDocumentsValid = computed(
    () =>
      this.driverDocuments().length > 0 &&
      this.driverDocuments().every((document) => !!document.expiresOn && !!document.file),
  );
  protected readonly createdDriverId = signal<string | null>(null);
  protected readonly vehicleDocuments = signal<RegistryDocumentDraft[]>([
    { id: 1, type: 'REGISTRATION_CARD', expiresOn: '', file: null, uploaded: false },
  ]);
  protected readonly vehicleCreatedId = signal<string | null>(null);
  protected readonly vehicleRegistration = signal('');
  protected readonly vehicleType = signal<'TUK_TUK' | 'CYCLO_POUSSE'>('TUK_TUK');
  protected readonly vehicleOwnerMode = signal<'existing' | 'new'>('existing');
  protected readonly vehicleOwnerId = signal('');
  protected readonly vehicleOwnerCreatedId = signal<string | null>(null);
  protected readonly vehicleOwnerFirstName = signal('');
  protected readonly vehicleOwnerLastName = signal('');
  protected readonly vehicleOwnerCin = signal('');
  protected readonly vehicleOwnerAddress = signal('');
  protected readonly vehicleOwnerPhone = signal('');
  protected readonly vehicleOwnerPhoto = signal<File | null>(null);
  protected readonly vehicleZone = signal('');
  protected readonly vehiclePhoto = signal<File | null>(null);
  protected readonly vehicleOwnerValid = computed(() =>
    this.vehicleOwnerMode() === 'existing'
      ? !!this.vehicleOwnerId()
      : !!(
          this.vehicleOwnerFirstName().trim() &&
          this.vehicleOwnerLastName().trim() &&
          this.vehicleOwnerCin().trim() &&
          this.vehicleOwnerAddress().trim() &&
          this.vehicleOwnerPhone().trim() &&
          this.vehicleOwnerPhoto()
        ),
  );
  protected readonly assignmentVehicleId = signal('');
  protected readonly assignmentDriverId = signal('');
  protected readonly assignmentStartsAt = signal('');
  protected readonly reportDecision = signal<AuthorityReport | null>(null);
  protected readonly reportDecisionReason = signal('');
  private readonly visibleContactNumbers = signal<Set<string>>(new Set());
  protected readonly reportEvidenceDialog = signal<AuthorityReport | null>(null);
  protected readonly reportEvidenceLoading = signal(false);
  protected readonly reportEvidenceError = signal<string | null>(null);
  protected readonly reportEvidenceItems = signal<Array<{ id: string; url: string; contentType: string; createdAt: string }>>([]);
  protected readonly canValidate = computed(() => this.session.account?.role === 'ADMIN');
  protected readonly canManage = this.canValidate;
  protected readonly canManageQr = this.canValidate;
  protected readonly canReviewReports = computed(() =>
    ['ADMIN', 'MUNICIPAL_AGENT', 'DECISION_MAKER'].includes(this.session.account?.role ?? ''),
  );
  protected readonly filteredOwners = computed(() =>
    this.filter(
      this.owners(),
      (owner) => `${owner.first_name} ${owner.last_name} ${owner.phone} ${owner.id}`,
    ),
  );
  protected readonly filteredDrivers = computed(() =>
    this.filter(
      this.drivers(),
      (driver) => `${driver.first_name} ${driver.last_name} ${driver.phone} ${driver.id}`,
    ),
  );
  protected readonly filteredVehicles = computed(() =>
    this.filter(
      this.vehicles(),
      (vehicle) => `${vehicle.registration_number} ${vehicle.type} ${vehicle.id}`,
    ),
  );
  protected readonly filteredAssignments = computed(() =>
    this.filter(
      this.assignments(),
      (assignment) => `${assignment.vehicle_id} ${assignment.driver_id} ${assignment.id}`,
    ),
  );
  protected readonly visibleOwners = computed(() => this.paginate(this.filteredOwners()));
  protected readonly visibleDrivers = computed(() => this.paginate(this.filteredDrivers()));
  protected readonly visibleVehicles = computed(() => this.paginate(this.filteredVehicles()));
  protected readonly visibleAssignments = computed(() => this.paginate(this.filteredAssignments()));
  protected readonly filteredReports = computed(() =>
    this.filter(
      this.reports(),
      (report) =>
        `${report.target_type} ${report.target_id} ${report.reason_code} ${report.description} ${report.reporter_id} ${report.fraud_analysis.answer ?? ''} ${report.fraud_analysis.findings?.map((finding) => `${finding.title} ${finding.detail}`).join(' ') ?? ''}`,
    ),
  );
  protected readonly visibleReports = computed(() => this.paginate(this.filteredReports()));
  protected toggleContactNumber(reportId: string, contactType: 'driver' | 'owner'): void {
    const key = `${reportId}:${contactType}`;
    this.visibleContactNumbers.update((visible) => {
      const updated = new Set(visible);
      if (updated.has(key)) updated.delete(key);
      else updated.add(key);
      return updated;
    });
  }

  protected isContactNumberVisible(reportId: string, contactType: 'driver' | 'owner'): boolean {
    return this.visibleContactNumbers().has(`${reportId}:${contactType}`);
  }

  protected readonly pageCount = computed(() =>
    Math.max(1, Math.ceil(this.currentItemCount() / 20)),
  );
  protected readonly documentTypes: Array<{ value: DocumentType; label: string }> = [
    { value: 'IDENTITY_CARD', label: 'Pièce d’identité' },
    { value: 'PATENTE', label: 'Patente' },
    { value: 'PURPLE_CARD', label: 'Carte violette' },
    { value: 'INSPECTION', label: 'Visite technique' },
    { value: 'CONFORMITY', label: 'Attestation de conformité' },
    { value: 'INSURANCE', label: 'Assurance' },
    { value: 'REGISTRATION_CARD', label: 'Carte grise' },
    { value: 'VIGNETTE', label: 'Vignette' },
    { value: 'DRIVER_LICENSE', label: 'Permis de conduire' },
    { value: 'PROVISIONAL_LICENSE_1', label: 'Première licence provisoire' },
    { value: 'PROVISIONAL_LICENSE_2', label: 'Deuxième licence provisoire' },
    { value: 'CAPACITY_CERTIFICATE', label: 'Certificat de capacité' },
    { value: 'OPERATING_AUTHORIZATION', label: 'Autorisation d’exploitation' },
    { value: 'OTHER', label: 'Autre' },
  ];
  protected readonly driverDocumentTypes = this.documentTypes.filter((type) =>
    ['IDENTITY_CARD', 'CAPACITY_CERTIFICATE', 'DRIVER_LICENSE', 'OTHER'].includes(type.value),
  );
  protected readonly vehicleDocumentTypes = computed(() => {
    const requiredTypes: DocumentType[] =
      this.vehicleType() === 'CYCLO_POUSSE'
        ? ['VIGNETTE']
        : [
            'REGISTRATION_CARD',
            'PATENTE',
            'PURPLE_CARD',
            'INSPECTION',
            'CONFORMITY',
            'INSURANCE',
            'PROVISIONAL_LICENSE_1',
            'PROVISIONAL_LICENSE_2',
            'OPERATING_AUTHORIZATION',
          ];
    return this.documentTypes.filter(
      (type) => requiredTypes.includes(type.value) || type.value === 'OTHER',
    );
  });
  protected readonly vehicleDocumentsValid = computed(
    () =>
      this.vehicleDocuments().length > 0 &&
      this.vehicleDocuments().every(
        (document) =>
          !!document.expiresOn &&
          !!document.file &&
          this.vehicleDocumentTypes().some((type) => type.value === document.type),
      ),
  );
  private nextDriverDocumentId = 2;
  private nextVehicleDocumentId = 2;
  constructor() {
    if (this.reportsOnly) this.activeTab.set('reports');
    this.load();
  }

  protected setTab(tab: RegistryTab): void {
    this.activeTab.set(tab);
    this.searchTerm.set('');
    this.statusFilter.set('');
    this.currentPage.set(1);
    this.notice.set(null);
  }

  protected setSearch(event: Event): void {
    this.searchTerm.set((event.target as HTMLInputElement).value);
    this.currentPage.set(1);
  }

  protected setStatusFilter(event: Event): void {
    this.statusFilter.set((event.target as HTMLSelectElement).value);
    this.currentPage.set(1);
  }

  protected previousPage(): void {
    this.currentPage.update((page) => Math.max(1, page - 1));
  }

  protected nextPage(): void {
    this.currentPage.update((page) => Math.min(this.pageCount(), page + 1));
  }

  protected load(): void {
    this.loading.set(true);
    this.error.set(null);
    this.documentsError.set(null);
    forkJoin({
      owners: this.api.owners(),
      drivers: this.api.drivers(),
      vehicles: this.api.vehicles(),
      documents: this.api.documents().pipe(
        catchError(() => {
          this.documentsError.set(
            'Impossible de charger les documents. Le registre reste accessible ; réessayez avant d’approuver un chauffeur.',
          );
          return of([] as RegistryDocument[]);
        }),
      ),
      assignments: this.api.assignments(),
      reports: this.api.authorityReports(),
    })
      .pipe(finalize(() => this.loading.set(false)))
      .subscribe({
        next: (result) => {
          this.owners.set(result.owners);
          this.drivers.set(result.drivers);
          this.vehicles.set(result.vehicles);
          this.documents.set(result.documents);
          this.assignments.set(result.assignments);
          this.reports.set(result.reports);
          this.currentPage.set(1);
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Impossible de charger le registre.')),
      });
  }

  protected validateOwner(owner: OwnerProfile, decision: 'APPROVE' | 'REJECT'): void {
    if (!this.canValidate()) return;
    const reason = decision === 'REJECT' ? window.prompt('Motif du refus')?.trim() : '';
    if (decision === 'REJECT' && !reason) return;
    if (!this.confirmValidation(decision, 'ce propriétaire')) return;
    this.run(owner.id, this.api.validateOwner(owner.id, decision, reason));
  }

  protected validateDriver(driver: DriverProfile, decision: 'APPROVE' | 'REJECT'): void {
    if (!this.canValidate()) return;
    const reason = decision === 'REJECT' ? window.prompt('Motif du refus')?.trim() : '';
    if (decision === 'REJECT' && !reason) return;
    const pendingDocuments =
      decision === 'APPROVE'
        ? this.documents().filter(
            (document) => document.driver_id === driver.id && document.status === 'PENDING',
          )
        : [];
    if (decision === 'APPROVE' && this.documentsError()) {
      this.error.set('Impossible d’approuver le chauffeur : les documents du dossier sont indisponibles.');
      return;
    }

    const confirmed =
      decision === 'APPROVE' && pendingDocuments.length
        ? window.confirm(
            `Approuver ce chauffeur et valider automatiquement ses ${pendingDocuments.length} document(s) en attente ?`,
          )
        : this.confirmValidation(decision, 'ce chauffeur');
    if (!confirmed) return;

    let request: Observable<unknown> = of(null);
    for (const document of pendingDocuments) {
      request = request.pipe(
        concatMap(() =>
          this.api.validateDocument(document.id, 'APPROVE').pipe(
            tap((validated) =>
              this.documents.update((documents) =>
                documents.map((item) => (item.id === validated.id ? validated : item)),
              ),
            ),
          ),
        ),
      );
    }
    request = request.pipe(
      concatMap(() => this.api.validateDriver(driver.id, decision, reason)),
    );
    this.run(
      driver.id,
      request,
      () => {
        if (decision === 'APPROVE') this.loadDetail('driver', driver.id);
      },
      pendingDocuments.length
        ? 'Le chauffeur et ses documents ont été approuvés.'
        : 'La validation a été enregistrée.',
    );
  }

  protected validateVehicle(vehicle: Vehicle, decision: 'APPROVE' | 'REJECT'): void {
    if (!this.canValidate()) return;
    const reason = decision === 'REJECT' ? window.prompt('Motif du refus')?.trim() : '';
    if (decision === 'REJECT' && !reason) return;
    if (!this.confirmValidation(decision, 'ce véhicule')) return;
    this.run(vehicle.id, this.api.validateVehicle(vehicle.id, decision, reason), () => {
      if (decision === 'APPROVE') this.loadDetail('vehicle', vehicle.id);
    });
  }

  protected validateDocument(document: RegistryDocument, decision: 'APPROVE' | 'REJECT'): void {
    if (!this.canValidate()) return;
    const reason = decision === 'REJECT' ? window.prompt('Motif du refus')?.trim() : '';
    if (decision === 'REJECT' && !reason) return;
    if (!this.confirmValidation(decision, 'ce document')) return;
    this.run(document.id, this.api.validateDocument(document.id, decision, reason));
  }

  protected validateDetailProfile(detail: RegistryDetail): void {
    if (detail.kind === 'driver') {
      const driver = this.drivers().find((item) => item.id === detail.id);
      if (driver) this.validateDriver(driver, 'APPROVE');
    } else if (detail.kind === 'vehicle') {
      const vehicle = this.vehicles().find((item) => item.id === detail.id);
      if (vehicle) this.validateVehicle(vehicle, 'APPROVE');
    }
  }

  protected revokeActiveQr(): void {
    const qr = this.activeQr();
    if (!qr || !this.canManageQr()) return;
    const reason = window.prompt('Motif de révocation du QR')?.trim();
    if (!reason || !window.confirm('Révoquer ce QR ? Cette action ne peut pas être annulée.'))
      return;
    this.pendingId.set(qr.id);
    this.api
      .revokeQr(qr.id, reason)
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.notice.set('Le QR a été révoqué.');
          this.loadQr(qr.subject_type === 'VEHICLE' ? 'vehicle' : 'driver', qr.subject_id);
        },
        error: (error: unknown) =>
          this.qrError.set(this.errorMessage(error, 'Révocation du QR impossible.')),
      });
  }

  protected printQr(): void {
    if (!this.qrImageUrl() || !this.activeQr()) return;
    document.body.classList.add('printing-qr');
    window.addEventListener('afterprint', () => document.body.classList.remove('printing-qr'), { once: true });
    window.print();
  }

  protected async downloadDriverBadge(driverId: string): Promise<void> {
    const driver = this.drivers().find((item) => item.id === driverId);
    const qr = this.activeQr();
    if (
      !driver ||
      driver.status !== 'ACTIVE' ||
      !qr ||
      qr.subject_type !== 'DRIVER' ||
      !this.canManage()
    )
      return;

    const certificate = this.documents()
      .filter(
        (document) =>
          document.driver_id === driverId &&
          document.type === 'CAPACITY_CERTIFICATE' &&
          document.status === 'ACTIVE',
      )
      .sort((left, right) => left.expires_on.localeCompare(right.expires_on))
      .at(-1);
    if (!certificate) {
      this.badgeError.set('Validez un certificat de capacité avant de créer le badge.');
      return;
    }

    this.badgeGenerating.set(true);
    this.badgeError.set(null);
    try {
      const [qrBlob, photoBlob] = await Promise.all([
        firstValueFrom(this.api.driverQrImage(driverId)),
        firstValueFrom(this.api.publicDriverQrPhoto(qr.token)),
      ]);
      const [qrImage, photoImage] = await Promise.all([
        this.imageBlobToPngDataUrl(qrBlob),
        this.imageBlobToPngDataUrl(photoBlob),
      ]);
      const { jsPDF } = await import('jspdf');
      const pdf = new jsPDF({ orientation: 'landscape', unit: 'mm', format: [90, 56] });
      pdf.setFillColor(250, 248, 242);
      pdf.roundedRect(1, 1, 88, 54, 2, 2, 'F');
      pdf.setDrawColor(23, 61, 54);
      pdf.roundedRect(1, 1, 88, 54, 2, 2, 'S');
      pdf.setTextColor(23, 61, 54);
      pdf.setFont('helvetica', 'bold');
      pdf.setFontSize(10);
      pdf.text('MOBI’501 · TOAMASINA', 5, 8);
      pdf.setFontSize(7);
      pdf.text('BADGE CHAUFFEUR', 85, 8, { align: 'right' });
      pdf.addImage(photoImage, 'PNG', 5, 13, 20, 26);
      pdf.setTextColor(37, 45, 42);
      pdf.setFontSize(9);
      pdf.text(pdf.splitTextToSize(this.fullName(driver.first_name, driver.last_name), 32), 29, 17);
      pdf.setFont('helvetica', 'normal');
      pdf.setFontSize(7);
      pdf.text(`CIN : ${driver.cin || 'Non renseigné'}`, 29, 27);
      pdf.text(`Téléphone : ${driver.phone || 'Non renseigné'}`, 29, 33);
      pdf.text(`Certificat de capacité : ${this.date(certificate.expires_on)}`, 29, 39);
      pdf.text(`Statut : ${this.statusLabel(driver.status)}`, 29, 45);
      pdf.addImage(qrImage, 'PNG', 62, 13, 22, 22);
      pdf.setFontSize(5.5);
      pdf.text('Conformité vérifiée en temps réel au contrôle.', 5, 51);
      pdf.save(`mobi501-badge-chauffeur-${driver.id}.pdf`);
    } catch (error: unknown) {
      this.badgeError.set(
        this.errorMessage(error, 'Génération du badge impossible. Vérifiez le QR et la photo du chauffeur.'),
      );
    } finally {
      this.badgeGenerating.set(false);
    }
  }

  private imageBlobToPngDataUrl(blob: Blob): Promise<string> {
    return new Promise((resolve, reject) => {
      const objectUrl = URL.createObjectURL(blob);
      const image = new Image();
      image.onload = () => {
        URL.revokeObjectURL(objectUrl);
        try {
          const canvas = document.createElement('canvas');
          canvas.width = image.naturalWidth;
          canvas.height = image.naturalHeight;
          const context = canvas.getContext('2d');
          if (!context || !canvas.width || !canvas.height) {
            reject(new Error('Image de badge invalide.'));
            return;
          }
          context.drawImage(image, 0, 0);
          resolve(canvas.toDataURL('image/png'));
        } catch (error: unknown) {
          reject(error);
        }
      };
      image.onerror = () => {
        URL.revokeObjectURL(objectUrl);
        reject(new Error('Image de badge illisible.'));
      };
      image.src = objectUrl;
    });
  }

  protected fullName(firstName: string, lastName: string, fallback = 'Sans nom'): string {
    return `${firstName} ${lastName}`.trim() || fallback;
  }

  protected date(value: string): string {
    return new Intl.DateTimeFormat('fr-FR', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    }).format(new Date(value));
  }

  protected statusLabel(status: string): string {
    return (
      (
        {
          PENDING: 'En attente',
          ACTIVE: 'Actif',
          REJECTED: 'Refusé',
          SUSPENDED: 'Suspendu',
          ISSUED: 'Délivré',
          PENDING_GENERATION: 'Génération en cours',
          REVOKED: 'Révoqué',
          EXPIRED: 'Expiré',
          GENERATION_FAILED: 'Échec de génération',
        } as Record<string, string>
      )[status] ?? status
    );
  }

  protected detailLabel(kind: DetailKind): string {
    return {
      owner: 'Fiche propriétaire',
      driver: 'Fiche chauffeur',
      vehicle: 'Fiche véhicule',
      document: 'Fiche document',
      assignment: 'Fiche affectation',
    }[kind];
  }

  protected openDetail(kind: DetailKind, id: string): void {
    this.loadDetail(kind, id);
  }

  protected closeDetail(): void {
    this.detailRequestId++;
    this.qrRequestId++;
    this.detail.set(null);
    this.activeQr.set(null);
    this.clearQrImage();
    this.detailError.set(null);
  }

  protected openOwnerForm(): void {
    this.ownerFormOpen.set(true);
  }

  protected setPersonFirstName(event: Event): void {
    this.personFirstName.set((event.target as HTMLInputElement).value);
  }

  protected setPersonLastName(event: Event): void {
    this.personLastName.set((event.target as HTMLInputElement).value);
  }

  protected setPersonCin(event: Event): void {
    this.personCin.set((event.target as HTMLInputElement).value);
  }

  protected setPersonAddress(event: Event): void {
    this.personAddress.set((event.target as HTMLInputElement).value);
  }

  protected setPersonPhone(event: Event): void {
    this.personPhone.set((event.target as HTMLInputElement).value);
  }

  protected closePersonForms(): void {
    this.ownerFormOpen.set(false);
    this.driverFormOpen.set(false);
    if (this.createdDriverId()) return;
    this.resetPersonForm();
  }

  private resetPersonForm(): void {
    this.personFirstName.set('');
    this.personLastName.set('');
    this.personCin.set('');
    this.personAddress.set('');
    this.personPhone.set('');
    this.personPhoto.set(null);
    this.driverDocuments.set([
      { id: 1, type: 'IDENTITY_CARD', expiresOn: '', file: null, uploaded: false },
    ]);
    this.nextDriverDocumentId = 2;
    this.createdDriverId.set(null);
  }

  protected openDriverForm(): void {
    this.driverFormOpen.set(true);
  }

  protected setPersonPhoto(event: Event): void {
    this.personPhoto.set((event.target as HTMLInputElement).files?.[0] ?? null);
  }

  protected addDriverDocument(): void {
    this.driverDocuments.update((documents) => [
      ...documents,
      {
        id: this.nextDriverDocumentId++,
        type: 'IDENTITY_CARD',
        expiresOn: '',
        file: null,
        uploaded: false,
      },
    ]);
  }

  protected removeDriverDocument(id: number): void {
    this.driverDocuments.update((documents) =>
      documents.length > 1
        ? documents.filter((document) => document.id !== id || document.uploaded)
        : documents,
    );
  }

  protected setDriverDocumentType(id: number, event: Event): void {
    const type = (event.target as HTMLSelectElement).value as DocumentType;
    if (!this.driverDocumentTypes.some((item) => item.value === type)) return;
    this.driverDocuments.update((documents) =>
      documents.map((document) => (document.id === id ? { ...document, type } : document)),
    );
  }

  protected setDriverDocumentExpiry(id: number, event: Event): void {
    const expiresOn = (event.target as HTMLInputElement).value;
    this.driverDocuments.update((documents) =>
      documents.map((document) => (document.id === id ? { ...document, expiresOn } : document)),
    );
  }

  protected setDriverDocumentFile(id: number, event: Event): void {
    const file = (event.target as HTMLInputElement).files?.[0] ?? null;
    this.driverDocuments.update((documents) =>
      documents.map((document) => (document.id === id ? { ...document, file } : document)),
    );
  }

  protected createPerson(kind: 'owner' | 'driver'): void {
    const photo = this.personPhoto();
    if (
      !this.canManage() ||
      !photo ||
      !this.personFirstName().trim() ||
      !this.personLastName().trim() ||
      !this.personCin().trim() ||
      !this.personAddress().trim() ||
      !this.personPhone().trim()
    )
      return;
    const payload = {
      first_name: this.personFirstName().trim(),
      last_name: this.personLastName().trim(),
      cin: this.personCin().trim(),
      address: this.personAddress().trim(),
      phone: this.personPhone().trim(),
      photo,
    };

    if (kind === 'owner') {
      this.error.set(null);
      this.pendingId.set('new-owner');
      this.api
        .createOwner(payload)
        .pipe(finalize(() => this.pendingId.set(null)))
        .subscribe({
          next: () => {
            this.closePersonForms();
            this.load();
            this.notice.set('Le propriétaire a été enregistré.');
          },
          error: (error: unknown) =>
            this.error.set(this.errorMessage(error, 'Enregistrement impossible.')),
        });
      return;
    }

    if (!this.driverDocumentsValid()) return;
    this.error.set(null);
    this.pendingId.set(`new-${kind}`);
    const existingDriverId = this.createdDriverId();
    const driverRequest = existingDriverId
      ? of({ id: existingDriverId })
      : this.api.createDriver(payload).pipe(tap((driver) => this.createdDriverId.set(driver.id)));
    driverRequest
      .pipe(
        switchMap((driver) =>
          from(this.driverDocuments().filter((document) => !document.uploaded)).pipe(
            concatMap((document) =>
              this.api
                .createDocument({
                  driver_id: driver.id,
                  type: document.type,
                  expires_on: document.expiresOn,
                  file: document.file!,
                })
                .pipe(
                  tap(() =>
                    this.driverDocuments.update((documents) =>
                      documents.map((item) =>
                        item.id === document.id ? { ...item, uploaded: true } : item,
                      ),
                    ),
                  ),
                ),
            ),
          ),
        ),
        finalize(() => this.pendingId.set(null)),
      )
      .subscribe({
        complete: () => {
          this.createdDriverId.set(null);
          this.closePersonForms();
          this.load();
          this.notice.set('Le chauffeur et ses documents ont été enregistrés.');
        },
        error: (error: unknown) =>
          this.error.set(
            this.createdDriverId()
              ? this.errorMessage(
                  error,
                  'Le chauffeur est créé. Certains documents restent à envoyer ; réessayez sans recréer le profil.',
                )
              : this.errorMessage(error, 'Enregistrement du chauffeur impossible.'),
          ),
      });
  }

  protected openVehicleForm(): void {
    if (!this.vehicleOwnerCreatedId() && !this.vehicleCreatedId()) {
      this.vehicleOwnerMode.set(this.owners().length ? 'existing' : 'new');
    }
    this.vehicleFormOpen.set(true);
  }

  protected closeVehicleForm(): void {
    this.vehicleFormOpen.set(false);
    if (this.vehicleOwnerCreatedId() || this.vehicleCreatedId()) return;
    this.vehicleRegistration.set('');
    this.vehicleType.set('TUK_TUK');
    this.vehicleOwnerMode.set('existing');
    this.vehicleOwnerId.set('');
    this.vehicleOwnerFirstName.set('');
    this.vehicleOwnerLastName.set('');
    this.vehicleOwnerCin.set('');
    this.vehicleOwnerAddress.set('');
    this.vehicleOwnerPhone.set('');
    this.vehicleOwnerPhoto.set(null);
    this.vehicleZone.set('');
    this.vehiclePhoto.set(null);
    this.vehicleDocuments.set([
      { id: 1, type: 'REGISTRATION_CARD', expiresOn: '', file: null, uploaded: false },
    ]);
    this.nextVehicleDocumentId = 2;
  }

  protected setVehiclePhoto(event: Event): void {
    this.vehiclePhoto.set((event.target as HTMLInputElement).files?.[0] ?? null);
  }

  protected setVehicleOwnerMode(event: Event): void {
    if (this.vehicleOwnerCreatedId()) return;
    this.vehicleOwnerMode.set((event.target as HTMLSelectElement).value as 'existing' | 'new');
    this.vehicleOwnerId.set('');
  }

  protected setVehicleOwnerFirstName(event: Event): void {
    this.vehicleOwnerFirstName.set((event.target as HTMLInputElement).value);
  }

  protected setVehicleOwnerLastName(event: Event): void {
    this.vehicleOwnerLastName.set((event.target as HTMLInputElement).value);
  }

  protected setVehicleOwnerCin(event: Event): void {
    this.vehicleOwnerCin.set((event.target as HTMLInputElement).value);
  }

  protected setVehicleOwnerAddress(event: Event): void {
    this.vehicleOwnerAddress.set((event.target as HTMLInputElement).value);
  }

  protected setVehicleOwnerPhone(event: Event): void {
    this.vehicleOwnerPhone.set((event.target as HTMLInputElement).value);
  }

  protected setVehicleOwnerPhoto(event: Event): void {
    this.vehicleOwnerPhoto.set((event.target as HTMLInputElement).files?.[0] ?? null);
  }

  protected addVehicleDocument(): void {
    this.vehicleDocuments.update((documents) => [
      ...documents,
      {
        id: this.nextVehicleDocumentId++,
        type: this.vehicleDocumentTypes()[0].value,
        expiresOn: '',
        file: null,
        uploaded: false,
      },
    ]);
  }

  protected removeVehicleDocument(id: number): void {
    this.vehicleDocuments.update((documents) =>
      documents.length > 1
        ? documents.filter((document) => document.id !== id || document.uploaded)
        : documents,
    );
  }

  protected setVehicleDocumentType(id: number, event: Event): void {
    const type = (event.target as HTMLSelectElement).value as DocumentType;
    if (!this.vehicleDocumentTypes().some((item) => item.value === type)) return;
    this.vehicleDocuments.update((documents) =>
      documents.map((document) => (document.id === id ? { ...document, type } : document)),
    );
  }

  protected setVehicleDocumentExpiry(id: number, event: Event): void {
    const expiresOn = (event.target as HTMLInputElement).value;
    this.vehicleDocuments.update((documents) =>
      documents.map((document) => (document.id === id ? { ...document, expiresOn } : document)),
    );
  }

  protected setVehicleDocumentFile(id: number, event: Event): void {
    const file = (event.target as HTMLInputElement).files?.[0] ?? null;
    this.vehicleDocuments.update((documents) =>
      documents.map((document) => (document.id === id ? { ...document, file } : document)),
    );
  }

  protected setVehicleRegistration(event: Event): void {
    this.vehicleRegistration.set((event.target as HTMLInputElement).value);
  }

  protected setVehicleType(event: Event): void {
    const type = (event.target as HTMLSelectElement).value as Vehicle['type'];
    this.vehicleType.set(type);
    const allowedTypes = this.vehicleDocumentTypes();
    this.vehicleDocuments.update((documents) =>
      documents.map((document) =>
        allowedTypes.some((item) => item.value === document.type)
          ? document
          : { ...document, type: allowedTypes[0].value },
      ),
    );
  }

  protected setVehicleOwner(event: Event): void {
    this.vehicleOwnerId.set((event.target as HTMLSelectElement).value);
  }

  protected setVehicleZone(event: Event): void {
    this.vehicleZone.set((event.target as HTMLInputElement).value);
  }

  protected createVehicle(): void {
    if (
      !this.canManage() ||
      !this.vehicleRegistration().trim() ||
      !this.vehicleOwnerValid() ||
      !this.vehicleDocumentsValid()
    )
      return;
    const existingVehicleId = this.vehicleCreatedId();
    const vehicleRequest = existingVehicleId
      ? of({ id: existingVehicleId })
      : this.createVehicleRecord();
    this.error.set(null);
    this.pendingId.set('new-vehicle');
    vehicleRequest
      .pipe(
        switchMap((vehicle) =>
          from(this.vehicleDocuments().filter((document) => !document.uploaded)).pipe(
            concatMap((document) =>
              this.api
                .createDocument({
                  vehicle_id: vehicle.id,
                  type: document.type,
                  expires_on: document.expiresOn,
                  file: document.file!,
                })
                .pipe(
                  tap(() =>
                    this.vehicleDocuments.update((documents) =>
                      documents.map((item) =>
                        item.id === document.id ? { ...item, uploaded: true } : item,
                      ),
                    ),
                  ),
                ),
            ),
          ),
        ),
      )
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        complete: () => {
          this.vehicleOwnerCreatedId.set(null);
          this.vehicleCreatedId.set(null);
          this.closeVehicleForm();
          this.notice.set('Le véhicule et ses documents ont été enregistrés.');
          this.load();
        },
        error: (error: unknown) =>
          this.error.set(
            this.errorMessage(
              error,
              this.vehicleCreatedId()
                ? 'Le véhicule est créé. Certains documents restent à envoyer ; réessayez sans recréer le véhicule.'
                : this.vehicleOwnerCreatedId()
                  ? 'Le propriétaire est créé, mais le véhicule n’a pas été enregistré. Réessayez sans recréer le propriétaire.'
                  : 'Enregistrement du véhicule impossible.',
            ),
          ),
      });
  }

  private createVehicleRecord(): Observable<Vehicle> {
    const ownerId = this.vehicleOwnerCreatedId();
    const ownerRequest = ownerId
      ? of({ id: ownerId })
      : this.vehicleOwnerMode() === 'existing'
        ? of({ id: this.vehicleOwnerId() })
        : this.api
            .createOwner({
              first_name: this.vehicleOwnerFirstName().trim(),
              last_name: this.vehicleOwnerLastName().trim(),
              cin: this.vehicleOwnerCin().trim(),
              address: this.vehicleOwnerAddress().trim(),
              phone: this.vehicleOwnerPhone().trim(),
              photo: this.vehicleOwnerPhoto()!,
            })
            .pipe(tap((owner) => this.vehicleOwnerCreatedId.set(owner.id)));
    return ownerRequest.pipe(
      switchMap((owner) =>
        this.api
          .createVehicle({
            registration_number: this.vehicleRegistration().trim(),
            type: this.vehicleType(),
            owner_id: owner.id,
            declared_zone: this.vehicleZone().trim(),
            photo: this.vehiclePhoto() ?? undefined,
          })
          .pipe(tap((vehicle) => this.vehicleCreatedId.set(vehicle.id))),
      ),
    );
  }

  protected openAssignmentForm(): void {
    this.assignmentFormOpen.set(true);
    this.assignmentStartsAt.set(new Date().toISOString().slice(0, 16));
  }

  protected closeAssignmentForm(): void {
    this.assignmentFormOpen.set(false);
    this.assignmentVehicleId.set('');
    this.assignmentDriverId.set('');
    this.assignmentStartsAt.set('');
  }

  protected createAssignment(): void {
    const vehicleId = this.assignmentVehicleId();
    const driverId = this.assignmentDriverId();
    const startsAt = this.assignmentStartsAt();
    if (!this.canManage() || !vehicleId || !driverId || !startsAt) return;
    this.pendingId.set('new-assignment');
    this.api
      .createAssignment({
        vehicle_id: vehicleId,
        driver_id: driverId,
        starts_at: new Date(startsAt).toISOString(),
      })
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.closeAssignmentForm();
          this.notice.set('L’affectation a été créée.');
          this.load();
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Création de l’affectation impossible.')),
      });
  }

  protected endAssignment(assignment: Assignment): void {
    if (
      !this.canManage() ||
      assignment.ends_at ||
      !window.confirm('Terminer cette affectation maintenant ?')
    )
      return;
    this.pendingId.set(assignment.id);
    this.api
      .updateAssignment(assignment.id, { ends_at: new Date().toISOString() })
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.notice.set('L’affectation a été terminée.');
          this.load();
          this.loadDetail('assignment', assignment.id);
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Modification de l’affectation impossible.')),
      });
  }

  protected downloadRegistryDocument(document: RegistryDocument): void {
    if (!this.canManage()) return;
    this.pendingId.set(`document-file-${document.id}`);
    this.api
      .documentFile(document.id)
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: (file) => {
          const extension =
            file.type === 'application/pdf' ? 'pdf' : file.type === 'image/png' ? 'png' : 'jpg';
          this.downloadBlob(file, `${document.id}.${extension}`);
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Téléchargement du justificatif impossible.')),
      });
  }

  protected takeReport(report: AuthorityReport): void {
    if (!this.canReviewReports() || report.status !== 'SUBMITTED') return;
    this.pendingId.set(report.id);
    this.api
      .takeAuthorityReport(report.id)
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.notice.set('Le signalement a été pris en charge.');
          this.load();
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Prise en charge impossible.')),
      });
  }

  protected openReportEvidence(report: AuthorityReport): void {
    this.closeReportEvidence();
    this.reportEvidenceDialog.set(report);
    this.reportEvidenceError.set(null);
    this.reportEvidenceLoading.set(true);
    this.api.authorityReportEvidence(report.id).pipe(
      switchMap((evidence) => evidence.length
        ? forkJoin(evidence.map((item) => this.api.downloadAuthorityReportEvidence(report.id, item.id).pipe(
          map((blob) => ({
            id: item.id,
            url: URL.createObjectURL(blob),
            contentType: blob.type,
            createdAt: item.created_at,
          })),
        )))
        : of([])),
      finalize(() => this.reportEvidenceLoading.set(false)),
    ).subscribe({
      next: (items) => this.reportEvidenceItems.set(items),
      error: (error: unknown) => this.reportEvidenceError.set(this.errorMessage(error, 'Preuves privées indisponibles.')),
    });
  }

  protected closeReportEvidence(): void {
    for (const item of this.reportEvidenceItems()) URL.revokeObjectURL(item.url);
    this.reportEvidenceItems.set([]);
    this.reportEvidenceDialog.set(null);
    this.reportEvidenceError.set(null);
  }

  protected openReportDecision(report: AuthorityReport): void {
    if (this.canReviewReports() && report.status === 'IN_REVIEW') {
      this.reportDecision.set(report);
      this.reportDecisionReason.set('');
    }
  }

  protected closeReportDecision(): void {
    this.reportDecision.set(null);
    this.reportDecisionReason.set('');
  }

  protected setReportDecisionReason(event: Event): void {
    this.reportDecisionReason.set((event.target as HTMLTextAreaElement).value);
  }

  protected decideReport(decision: 'CONFIRM' | 'CLASSIFY'): void {
    const report = this.reportDecision();
    const reason = this.reportDecisionReason().trim();
    if (!report || !reason || !this.canReviewReports()) return;
    this.pendingId.set(report.id);
    this.api
      .decideAuthorityReport(report.id, decision, reason)
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.closeReportDecision();
          this.notice.set(
            decision === 'CONFIRM'
              ? 'Le signalement a été confirmé.'
              : 'Le signalement a été classé sans suite.',
          );
          this.load();
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Décision du signalement impossible.')),
      });
  }

  protected reportTargetLabel(type: AuthorityReport['target_type']): string {
    return {
      VEHICLE: 'Véhicule',
      DRIVER: 'Chauffeur',
      OWNER: 'Propriétaire',
      DOCUMENT: 'Document',
      ASSIGNMENT: 'Association',
    }[type];
  }

  protected reportReasonLabel(reason: string): string {
    return (
      {
        DOCUMENT: 'Document',
        IDENTITY: 'Identité',
        ASSOCIATION: 'Association',
        QR: 'QR code',
        FALSIFICATION: 'Falsification',
        DUPLICATE: 'Doublon',
        OTHER: 'Autre',
      }[reason] ?? reason
    );
  }

  protected reportStatusLabel(status: AuthorityReport['status']): string {
    return {
      SUBMITTED: 'À traiter',
      IN_REVIEW: 'Pris en charge',
      CONFIRMED: 'Confirmé',
      CLASSIFIED: 'Classé sans suite',
    }[status];
  }

  protected fraudSeverityLabel(severity: AuthorityReport['fraud_severity']): string {
    return {
      NONE: 'Aucun indice',
      LOW: 'Faible',
      MEDIUM: 'Modérée',
      HIGH: 'Élevée',
      CRITICAL: 'Très élevée',
    }[severity];
  }

  protected fraudAnalysisStatusLabel(
    status: AuthorityReport['fraud_analysis_status'],
  ): string {
    return {
      PENDING: 'Analyse en attente',
      RUNNING: 'Analyse en cours',
      READY: 'Analyse disponible',
      UNAVAILABLE: 'Analyse indisponible',
      FAILED: 'Analyse en échec',
    }[status];
  }

  protected qrFileName(qr: QRCode): string {
    const subject = qr.subject_type === 'DRIVER' ? 'chauffeur' : 'vehicule';
    return `mobi501-${subject}-${qr.subject_id}.svg`;
  }

  private downloadBlob(file: Blob, filename: string): void {
    const url = URL.createObjectURL(file);
    const link = document.createElement('a');
    link.href = url;
    link.download = filename;
    link.hidden = true;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 0);
  }

  protected documentLabel(type: DocumentType): string {
    return this.documentTypes.find((item) => item.value === type)?.label ?? type;
  }

  protected setAssignmentVehicle(event: Event): void {
    this.assignmentVehicleId.set((event.target as HTMLSelectElement).value);
  }

  protected setAssignmentDriver(event: Event): void {
    this.assignmentDriverId.set((event.target as HTMLSelectElement).value);
  }

  protected setAssignmentStart(event: Event): void {
    this.assignmentStartsAt.set((event.target as HTMLInputElement).value);
  }

  private run(
    id: string,
    request: Observable<unknown>,
    onSuccess?: () => void,
    successMessage = 'La validation a été enregistrée.',
  ): void {
    this.pendingId.set(id);
    request.subscribe({
      next: () => {
        this.pendingId.set(null);
        this.notice.set(successMessage);
        this.load();
        onSuccess?.();
      },
      error: (error: unknown) => {
        this.pendingId.set(null);
        this.error.set(this.errorMessage(error, 'Action de validation impossible.'));
      },
    });
  }

  private filter<T extends object>(items: T[], searchable: (item: T) => string): T[] {
    const query = this.searchTerm().trim().toLocaleLowerCase('fr');
    const status = this.statusFilter();
    return items.filter(
      (item) =>
        (!query || searchable(item).toLocaleLowerCase('fr').includes(query)) &&
        (!status || this.matchesStatus(item, status)),
    );
  }

  private matchesStatus(item: object, status: string): boolean {
    if ('status' in item) return item['status'] === status;
    if ('ends_at' in item) {
      return status === 'ACTIVE'
        ? item['ends_at'] === null
        : status === 'ENDED' && item['ends_at'] !== null;
    }
    return false;
  }

  private paginate<T>(items: T[]): T[] {
    const start = (this.currentPage() - 1) * 20;
    return items.slice(start, start + 20);
  }

  private currentItemCount(): number {
    switch (this.activeTab()) {
      case 'owners':
        return this.filteredOwners().length;
      case 'drivers':
        return this.filteredDrivers().length;
      case 'vehicles':
        return this.filteredVehicles().length;
      case 'assignments':
        return this.filteredAssignments().length;
      case 'reports':
        return this.filteredReports().length;
    }
  }

  private loadDetail(kind: DetailKind, id: string): void {
    this.qrRequestId++;
    this.detail.set(null);
    this.badgeError.set(null);
    this.activeQr.set(null);
    this.clearQrImage();
    this.qrError.set(null);
    switch (kind) {
      case 'owner':
        this.loadDetailRequest(this.api.owner(id), (record) => this.makeOwnerDetail(record));
        break;
      case 'driver':
        this.loadDetailRequest(this.api.driver(id), (record) => this.makeDriverDetail(record));
        this.loadQr('driver', id);
        break;
      case 'vehicle':
        this.loadDetailRequest(this.api.vehicle(id), (record) => this.makeVehicleDetail(record));
        this.loadQr('vehicle', id);
        break;
      case 'assignment':
        this.loadDetailRequest(this.api.assignment(id), (record) =>
          this.makeAssignmentDetail(record),
        );
        break;
    }
  }

  private loadDetailRequest<T>(
    request: Observable<T>,
    makeDetail: (record: T) => RegistryDetail,
  ): void {
    const requestId = ++this.detailRequestId;
    this.detailLoading.set(true);
    this.detailError.set(null);
    request
      .pipe(
        finalize(() => {
          if (requestId === this.detailRequestId) this.detailLoading.set(false);
        }),
      )
      .subscribe({
        next: (record) => {
          if (requestId === this.detailRequestId) this.detail.set(makeDetail(record));
        },
        error: (error: unknown) => {
          if (requestId === this.detailRequestId) {
            this.detailError.set(this.errorMessage(error, 'Impossible de charger cette fiche.'));
          }
        },
      });
  }

  private loadQr(kind: 'vehicle' | 'driver', id: string): void {
    const requestId = ++this.qrRequestId;
    this.qrLoading.set(true);
    this.qrError.set(null);
    this.clearQrImage();
    const request = kind === 'vehicle' ? this.api.vehicleQr(id) : this.api.driverQr(id);
    request
      .pipe(
        catchError((error: unknown) => {
          if (requestId !== this.qrRequestId) return of(null);
          if (error instanceof HttpErrorResponse && error.status === 404) {
            this.activeQr.set(null);
            return of(null);
          }
          this.qrError.set(this.errorMessage(error, 'Impossible de charger le QR actif.'));
          return of(null);
        }),
        finalize(() => {
          if (requestId === this.qrRequestId) this.qrLoading.set(false);
        }),
      )
      .subscribe((qr) => {
        if (requestId !== this.qrRequestId) return;
        this.activeQr.set(qr);
        if (qr) this.loadQrImage(kind, id, requestId);
      });
  }

  private loadQrImage(kind: 'vehicle' | 'driver', id: string, requestId: number): void {
    this.qrImageLoading.set(true);
    const request = kind === 'vehicle' ? this.api.vehicleQrImage(id) : this.api.driverQrImage(id);
    request.pipe(finalize(() => {
      if (requestId === this.qrRequestId) this.qrImageLoading.set(false);
    })).subscribe({
      next: (blob) => {
        if (requestId !== this.qrRequestId) return;
        this.clearQrImage();
        this.qrImageUrl.set(URL.createObjectURL(blob));
      },
      error: (error: unknown) => {
        if (requestId === this.qrRequestId) {
          this.qrError.set(this.errorMessage(error, 'Impossible de générer l’image QR.'));
        }
      },
    });
  }

  private clearQrImage(): void {
    const url = this.qrImageUrl();
    if (url) URL.revokeObjectURL(url);
    this.qrImageUrl.set(null);
    this.qrImageLoading.set(false);
  }

  private makeOwnerDetail(owner: OwnerProfile): RegistryDetail {
    const ownedVehicles = this.vehicles().filter((vehicle) => vehicle.owner_id === owner.id);
    return {
      kind: 'owner',
      id: owner.id,
      title: this.fullName(owner.first_name, owner.last_name),
      fields: [
        { label: 'Statut', value: this.statusLabel(owner.status) },
        { label: 'Téléphone', value: owner.phone || '—' },
        { label: 'Identifiant', value: owner.id },
      ],
      related: [
        ...ownedVehicles.map((vehicle) => ({
          title: vehicle.registration_number,
          description: `Véhicule · ${this.statusLabel(vehicle.status)}`,
        })),
        ...this.documents()
          .filter(
            (document) =>
              document.owner_id === owner.id ||
              ownedVehicles.some((vehicle) => vehicle.id === document.vehicle_id),
          )
          .map((document) => ({
            title: this.documentLabel(document.type),
            description: `Document · échéance ${this.date(document.expires_on)}`,
          })),
      ],
    };
  }

  private makeDriverDetail(driver: DriverProfile): RegistryDetail {
    const assignments = this.assignments().filter((item) => item.driver_id === driver.id);
    return {
      kind: 'driver',
      id: driver.id,
      title: this.fullName(driver.first_name, driver.last_name),
      fields: [
        { label: 'Statut', value: this.statusLabel(driver.status) },
        { label: 'Téléphone', value: driver.phone || '—' },
        { label: 'Identifiant', value: driver.id },
      ],
      status: driver.status,
      related: [
        ...assignments.map((item) => {
          const vehicle = this.vehicles().find((entry) => entry.id === item.vehicle_id);
          return {
            title: vehicle?.registration_number ?? item.vehicle_id,
            description: `Affectation · ${this.date(item.starts_at)} — ${item.ends_at ? this.date(item.ends_at) : 'en cours'}`,
          };
        }),
      ],
    };
  }

  private makeVehicleDetail(vehicle: Vehicle): RegistryDetail {
    const owner = this.owners().find((entry) => entry.id === vehicle.owner_id);
    return {
      kind: 'vehicle',
      id: vehicle.id,
      title: vehicle.registration_number,
      fields: [
        { label: 'Type', value: vehicle.type === 'TUK_TUK' ? 'Tuk-tuk' : 'Cyclo-pousse' },
        { label: 'Statut', value: this.statusLabel(vehicle.status) },
        {
          label: 'Conformité',
          value:
            vehicle.is_compliant === null
              ? 'À vérifier'
              : vehicle.is_compliant
                ? 'Conforme'
                : 'Non conforme',
        },
        { label: 'Zone déclarée', value: 'Non exposée par l’API du registre' },
        {
          label: 'Propriétaire',
          value: owner ? this.fullName(owner.first_name, owner.last_name) : vehicle.owner_id,
        },
      ],
      status: vehicle.status,
      isCompliant: vehicle.is_compliant,
      related: [
        ...this.assignments()
          .filter((item) => item.vehicle_id === vehicle.id)
          .map((item) => {
            const driver = this.drivers().find((entry) => entry.id === item.driver_id);
            return {
              title: driver ? this.fullName(driver.first_name, driver.last_name) : item.driver_id,
              description: `Affectation · ${this.date(item.starts_at)} — ${item.ends_at ? this.date(item.ends_at) : 'en cours'}`,
            };
          }),
      ],
    };
  }

  private makeAssignmentDetail(assignment: Assignment): RegistryDetail {
    const vehicle = this.vehicles().find((entry) => entry.id === assignment.vehicle_id);
    const driver = this.drivers().find((entry) => entry.id === assignment.driver_id);
    return {
      kind: 'assignment',
      id: assignment.id,
      title: vehicle?.registration_number ?? assignment.vehicle_id,
      fields: [
        {
          label: 'Chauffeur',
          value: driver ? this.fullName(driver.first_name, driver.last_name) : assignment.driver_id,
        },
        { label: 'Début', value: this.date(assignment.starts_at) },
        { label: 'Fin', value: assignment.ends_at ? this.date(assignment.ends_at) : 'En cours' },
        { label: 'Identifiant', value: assignment.id },
      ],
      related: [],
    };
  }

  private errorMessage(error: unknown, fallback: string): string {
    if (!(error instanceof HttpErrorResponse)) return fallback;
    if (error.status === 403) return 'Cette opération n’est pas autorisée pour votre compte.';
    if (error.status === 409) return 'Cette opération entre en conflit avec l’état actuel.';
    if (error.status === 503) {
      return 'Un service requis est temporairement indisponible. Réessayez dans quelques instants.';
    }
    const body = error.error;
    if (typeof body === 'object' && body !== null) {
      const message = (body as Record<string, unknown>)['message'];
      if (typeof message === 'string') return message;
    }
    return fallback;
  }

  private confirmValidation(decision: 'APPROVE' | 'REJECT', target: string): boolean {
    const action = decision === 'APPROVE' ? 'Approuver' : 'Refuser';
    return window.confirm(`${action} ${target} ?`);
  }
}
