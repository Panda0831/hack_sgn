import { HttpErrorResponse } from '@angular/common/http';
import { Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { catchError, forkJoin, finalize, Observable, of } from 'rxjs';
import { AuthSessionService } from '../../../core/auth/auth-session.service';
import { RegistryApiService } from '../../../core/admin/registry-api.service';
import {
  Assignment,
  AuthorityReport,
  DocumentType,
  DriverProfile,
  IssuedDocument,
  OfficialDocumentType,
  OwnerProfile,
  QRCode,
  RegistryDocument,
  Vehicle,
} from '../../../core/admin/registry-api.models';

type RegistryTab =
  'owners' | 'drivers' | 'vehicles' | 'documents' | 'assignments' | 'issued-documents' | 'reports';
type DetailKind = 'owner' | 'driver' | 'vehicle' | 'document' | 'assignment';
interface RegistryDetail {
  kind: DetailKind;
  id: string;
  title: string;
  fields: Array<{ label: string; value: string }>;
  related: Array<{ title: string; description: string }>;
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
  private detailRequestId = 0;
  private qrRequestId = 0;

  protected readonly activeTab = signal<RegistryTab>('owners');
  protected readonly owners = signal<OwnerProfile[]>([]);
  protected readonly drivers = signal<DriverProfile[]>([]);
  protected readonly vehicles = signal<Vehicle[]>([]);
  protected readonly documents = signal<RegistryDocument[]>([]);
  protected readonly assignments = signal<Assignment[]>([]);
  protected readonly issuedDocuments = signal<IssuedDocument[]>([]);
  protected readonly reports = signal<AuthorityReport[]>([]);
  protected readonly loading = signal(true);
  protected readonly pendingId = signal<string | null>(null);
  protected readonly error = signal<string | null>(null);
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
  protected readonly assignmentFormOpen = signal(false);
  protected readonly uploadFormOpen = signal(false);
  protected readonly ownerFormOpen = signal(false);
  protected readonly driverFormOpen = signal(false);
  protected readonly vehicleFormOpen = signal(false);
  protected readonly personFirstName = signal('');
  protected readonly personLastName = signal('');
  protected readonly personCin = signal('');
  protected readonly personAddress = signal('');
  protected readonly personPhone = signal('');
  protected readonly personPhoto = signal<File | null>(null);
  protected readonly vehicleRegistration = signal('');
  protected readonly vehicleType = signal<'TUK_TUK' | 'CYCLO_POUSSE'>('TUK_TUK');
  protected readonly vehicleOwnerId = signal('');
  protected readonly vehicleZone = signal('');
  protected readonly vehiclePhoto = signal<File | null>(null);
  protected readonly selectedFile = signal<File | null>(null);
  protected readonly uploadTargetType = signal<'vehicle' | 'driver' | 'owner'>('vehicle');
  protected readonly uploadTargetId = signal('');
  protected readonly uploadType = signal<DocumentType>('OPERATING_PERMIT');
  protected readonly uploadExpiry = signal('');
  protected readonly assignmentVehicleId = signal('');
  protected readonly assignmentDriverId = signal('');
  protected readonly assignmentStartsAt = signal('');
  protected readonly issuedDocumentFormOpen = signal(false);
  protected readonly issuedDocumentType = signal<OfficialDocumentType>('CAPACITY_CERTIFICATE');
  protected readonly issuedDocumentTargetId = signal('');
  protected readonly reportDecision = signal<AuthorityReport | null>(null);
  protected readonly reportDecisionReason = signal('');
  protected readonly canValidate = computed(() => this.session.account?.role === 'ADMIN');
  protected readonly canManage = this.canValidate;
  protected readonly canIssueQr = this.canValidate;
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
  protected readonly filteredDocuments = computed(() =>
    this.filter(
      this.documents(),
      (document) =>
        `${document.type} ${document.vehicle_id ?? ''} ${document.driver_id ?? ''} ${document.id}`,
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
  protected readonly visibleDocuments = computed(() => this.paginate(this.filteredDocuments()));
  protected readonly visibleAssignments = computed(() => this.paginate(this.filteredAssignments()));
  protected readonly filteredIssuedDocuments = computed(() =>
    this.filter(
      this.issuedDocuments(),
      (document) => `${document.reference_number} ${document.document_type} ${document.id}`,
    ),
  );
  protected readonly filteredReports = computed(() =>
    this.filter(
      this.reports(),
      (report) =>
        `${report.target_type} ${report.target_id} ${report.reason_code} ${report.description} ${report.reporter_id}`,
    ),
  );
  protected readonly visibleIssuedDocuments = computed(() =>
    this.paginate(this.filteredIssuedDocuments()),
  );
  protected readonly visibleReports = computed(() => this.paginate(this.filteredReports()));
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
    { value: 'OPERATING_PERMIT', label: 'Autorisation d’exploitation (legacy)' },
    { value: 'OTHER', label: 'Autre' },
  ];

  constructor() {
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
    forkJoin({
      owners: this.api.owners(),
      drivers: this.api.drivers(),
      vehicles: this.api.vehicles(),
      documents: this.api.documents(),
      assignments: this.api.assignments(),
      issuedDocuments: this.api.issuedDocuments(),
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
          this.issuedDocuments.set(result.issuedDocuments);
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
    if (!this.confirmValidation(decision, 'ce chauffeur')) return;
    this.run(driver.id, this.api.validateDriver(driver.id, decision, reason), () => {
      if (decision === 'APPROVE') this.loadDetail('driver', driver.id);
    });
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

  protected issueVehicleQr(vehicle: Vehicle): void {
    if (!this.canIssueQr()) return;
    this.pendingId.set(vehicle.id);
    this.api
      .issueVehicleQr(vehicle.id)
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.error.set(null);
          this.notice.set('Le QR du véhicule a été émis.');
          this.loadDetail('vehicle', vehicle.id);
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Émission du QR véhicule impossible.')),
      });
  }

  protected issueDriverQr(driver: DriverProfile): void {
    if (!this.canIssueQr()) return;
    this.pendingId.set(driver.id);
    this.api
      .issueDriverQr(driver.id)
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.error.set(null);
          this.notice.set('Le QR du chauffeur a été émis.');
          this.loadDetail('driver', driver.id);
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Émission du QR chauffeur impossible.')),
      });
  }

  protected issueDetailQr(): void {
    const current = this.detail();
    if (!current) return;
    if (current.kind === 'vehicle') {
      const vehicle = this.vehicles().find((item) => item.id === current.id);
      if (vehicle) this.issueVehicleQr(vehicle);
    } else if (current.kind === 'driver') {
      const driver = this.drivers().find((item) => item.id === current.id);
      if (driver) this.issueDriverQr(driver);
    }
  }

  protected canIssueDetailQr(): boolean {
    const current = this.detail();
    if (current?.kind === 'vehicle') {
      return (
        this.canIssueQr() &&
        this.vehicles().some((vehicle) => vehicle.id === current.id && vehicle.status === 'ACTIVE')
      );
    }
    if (current?.kind === 'driver') {
      return (
        this.canIssueQr() &&
        this.drivers().some((driver) => driver.id === current.id && driver.status === 'ACTIVE')
      );
    }
    return false;
  }

  protected revokeActiveQr(): void {
    const qr = this.activeQr();
    if (!qr || !this.canIssueQr()) return;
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

  protected qrPhotoUrl(token: string): string {
    return this.api.publicQrPhotoUrl(token);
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
    this.personFirstName.set('');
    this.personLastName.set('');
    this.personCin.set('');
    this.personAddress.set('');
    this.personPhone.set('');
    this.personPhoto.set(null);
  }

  protected openDriverForm(): void {
    this.driverFormOpen.set(true);
  }

  protected setPersonPhoto(event: Event): void {
    this.personPhoto.set((event.target as HTMLInputElement).files?.[0] ?? null);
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
    this.pendingId.set(`new-${kind}`);
    const request =
      kind === 'owner' ? this.api.createOwner(payload) : this.api.createDriver(payload);
    request.pipe(finalize(() => this.pendingId.set(null))).subscribe({
      next: () => {
        this.closePersonForms();
        this.notice.set(
          kind === 'owner' ? 'Le propriétaire a été enregistré.' : 'Le chauffeur a été enregistré.',
        );
        this.load();
      },
      error: (error: unknown) =>
        this.error.set(this.errorMessage(error, 'Enregistrement impossible.')),
    });
  }

  protected openVehicleForm(): void {
    this.vehicleFormOpen.set(true);
  }

  protected closeVehicleForm(): void {
    this.vehicleFormOpen.set(false);
    this.vehicleRegistration.set('');
    this.vehicleType.set('TUK_TUK');
    this.vehicleOwnerId.set('');
    this.vehicleZone.set('');
    this.vehiclePhoto.set(null);
  }

  protected setVehiclePhoto(event: Event): void {
    this.vehiclePhoto.set((event.target as HTMLInputElement).files?.[0] ?? null);
  }

  protected setVehicleRegistration(event: Event): void {
    this.vehicleRegistration.set((event.target as HTMLInputElement).value);
  }

  protected setVehicleType(event: Event): void {
    this.vehicleType.set((event.target as HTMLSelectElement).value as 'TUK_TUK' | 'CYCLO_POUSSE');
  }

  protected setVehicleOwner(event: Event): void {
    this.vehicleOwnerId.set((event.target as HTMLSelectElement).value);
  }

  protected setVehicleZone(event: Event): void {
    this.vehicleZone.set((event.target as HTMLInputElement).value);
  }

  protected createVehicle(): void {
    if (!this.canManage() || !this.vehicleRegistration().trim() || !this.vehicleOwnerId()) return;
    this.pendingId.set('new-vehicle');
    this.api
      .createVehicle({
        registration_number: this.vehicleRegistration().trim(),
        type: this.vehicleType(),
        owner_id: this.vehicleOwnerId(),
        declared_zone: this.vehicleZone().trim(),
        photo: this.vehiclePhoto() ?? undefined,
      })
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.closeVehicleForm();
          this.notice.set('Le véhicule a été enregistré.');
          this.load();
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Enregistrement du véhicule impossible.')),
      });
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

  protected openIssuedDocumentForm(): void {
    this.issuedDocumentType.set('CAPACITY_CERTIFICATE');
    this.issuedDocumentTargetId.set('');
    this.issuedDocumentFormOpen.set(true);
  }

  protected closeIssuedDocumentForm(): void {
    this.issuedDocumentFormOpen.set(false);
    this.issuedDocumentTargetId.set('');
  }

  protected setIssuedDocumentType(event: Event): void {
    this.issuedDocumentType.set((event.target as HTMLSelectElement).value as OfficialDocumentType);
    this.issuedDocumentTargetId.set('');
  }

  protected setIssuedDocumentTarget(event: Event): void {
    this.issuedDocumentTargetId.set((event.target as HTMLSelectElement).value);
  }

  protected issueIssuedDocument(): void {
    const targetId = this.issuedDocumentTargetId();
    if (!this.canManage() || !targetId) return;
    const documentType = this.issuedDocumentType();
    this.pendingId.set('issue-official-document');
    this.api
      .issueIssuedDocument(documentType, targetId, crypto.randomUUID())
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.closeIssuedDocumentForm();
          this.notice.set('La demande de génération du titre officiel a été transmise.');
          this.load();
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Émission du titre officiel impossible.')),
      });
  }

  protected downloadIssuedDocument(document: IssuedDocument): void {
    if (!this.canManage() || !document.download_available) return;
    this.pendingId.set(`download-${document.id}`);
    this.api
      .downloadIssuedDocument(document.id)
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: (file) => this.downloadBlob(file, `${document.reference_number}.pdf`),
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Téléchargement du titre impossible.')),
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

  protected revokeIssuedDocument(document: IssuedDocument): void {
    if (!this.canManage()) return;
    const reason = window.prompt('Motif de révocation du titre')?.trim();
    if (!reason || !window.confirm(`Révoquer le titre ${document.reference_number} ?`)) return;
    this.pendingId.set(document.id);
    this.api
      .revokeIssuedDocument(document.id, reason)
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.notice.set('Le titre a été révoqué.');
          this.load();
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Révocation du titre impossible.')),
      });
  }

  protected renewIssuedDocument(document: IssuedDocument): void {
    if (!this.canManage() || !window.confirm(`Renouveler le titre ${document.reference_number} ?`))
      return;
    this.pendingId.set(document.id);
    this.api
      .renewIssuedDocument(document.id, crypto.randomUUID())
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.notice.set('La demande de renouvellement a été transmise.');
          this.load();
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Renouvellement du titre impossible.')),
      });
  }

  protected takeReport(report: AuthorityReport): void {
    if (!this.canManage() || report.status !== 'SUBMITTED') return;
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

  protected openReportDecision(report: AuthorityReport): void {
    if (this.canManage() && report.status === 'IN_REVIEW') {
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
    if (!report || !reason || !this.canManage()) return;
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

  protected issuedDocumentLabel(type: OfficialDocumentType): string {
    return type === 'CAPACITY_CERTIFICATE'
      ? 'Certificat de capacité'
      : 'Autorisation d’exploitation';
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

  protected openUploadForm(): void {
    this.uploadFormOpen.set(true);
  }

  protected closeUploadForm(): void {
    this.uploadFormOpen.set(false);
    this.selectedFile.set(null);
    this.uploadTargetId.set('');
    this.uploadExpiry.set('');
  }

  protected setSelectedFile(event: Event): void {
    this.selectedFile.set((event.target as HTMLInputElement).files?.[0] ?? null);
  }

  protected submitDocument(): void {
    if (!this.canManage() || !this.uploadTargetId() || !this.uploadExpiry() || !this.selectedFile())
      return;
    const target =
      this.uploadTargetType() === 'vehicle'
        ? { vehicle_id: this.uploadTargetId() }
        : this.uploadTargetType() === 'driver'
          ? { driver_id: this.uploadTargetId() }
          : { owner_id: this.uploadTargetId() };
    this.pendingId.set('new-document');
    this.api
      .createDocument({
        ...target,
        type: this.uploadType(),
        expires_on: this.uploadExpiry(),
        file: this.selectedFile()!,
      })
      .pipe(finalize(() => this.pendingId.set(null)))
      .subscribe({
        next: () => {
          this.closeUploadForm();
          this.notice.set('Le document a été ajouté.');
          this.load();
        },
        error: (error: unknown) =>
          this.error.set(this.errorMessage(error, 'Ajout du document impossible.')),
      });
  }

  protected targetTypeLabel(document: RegistryDocument): string {
    return document.vehicle_id ? 'Véhicule' : document.driver_id ? 'Chauffeur' : 'Propriétaire';
  }

  protected targetId(document: RegistryDocument): string {
    return document.vehicle_id ?? document.driver_id ?? document.owner_id ?? '—';
  }

  protected registryDocument(id: string): RegistryDocument | undefined {
    return this.documents().find((document) => document.id === id);
  }

  protected documentLabel(type: DocumentType): string {
    return this.documentTypes.find((item) => item.value === type)?.label ?? type;
  }

  protected setUploadTargetType(event: Event): void {
    this.uploadTargetType.set(
      (event.target as HTMLSelectElement).value as 'vehicle' | 'driver' | 'owner',
    );
    this.uploadTargetId.set('');
  }

  protected setUploadTargetId(event: Event): void {
    this.uploadTargetId.set((event.target as HTMLSelectElement).value);
  }

  protected setUploadType(event: Event): void {
    this.uploadType.set((event.target as HTMLSelectElement).value as DocumentType);
  }

  protected setUploadExpiry(event: Event): void {
    this.uploadExpiry.set((event.target as HTMLInputElement).value);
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

  private run(id: string, request: Observable<unknown>, onSuccess?: () => void): void {
    this.pendingId.set(id);
    request.subscribe({
      next: () => {
        this.pendingId.set(null);
        this.notice.set('La validation a été enregistrée.');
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
      case 'documents':
        return this.filteredDocuments().length;
      case 'assignments':
        return this.filteredAssignments().length;
      case 'issued-documents':
        return this.filteredIssuedDocuments().length;
      case 'reports':
        return this.filteredReports().length;
    }
  }

  private loadDetail(kind: DetailKind, id: string): void {
    this.qrRequestId++;
    this.detail.set(null);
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
      case 'document':
        this.loadDetailRequest(this.api.document(id), (record) => this.makeDocumentDetail(record));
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
      related: [
        ...assignments.map((item) => {
          const vehicle = this.vehicles().find((entry) => entry.id === item.vehicle_id);
          return {
            title: vehicle?.registration_number ?? item.vehicle_id,
            description: `Affectation · ${this.date(item.starts_at)} — ${item.ends_at ? this.date(item.ends_at) : 'en cours'}`,
          };
        }),
        ...this.documents()
          .filter((document) => document.driver_id === driver.id)
          .map((document) => ({
            title: this.documentLabel(document.type),
            description: `Document · échéance ${this.date(document.expires_on)}`,
          })),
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
        ...this.documents()
          .filter((document) => document.vehicle_id === vehicle.id)
          .map((document) => ({
            title: this.documentLabel(document.type),
            description: `Document · ${this.statusLabel(document.status)} · échéance ${this.date(document.expires_on)}`,
          })),
      ],
    };
  }

  private makeDocumentDetail(document: RegistryDocument): RegistryDetail {
    return {
      kind: 'document',
      id: document.id,
      title: this.documentLabel(document.type),
      fields: [
        { label: 'Statut', value: this.statusLabel(document.status) },
        { label: 'Cible', value: this.targetTypeLabel(document) },
        { label: 'Identifiant cible', value: this.targetId(document) },
        { label: 'Échéance', value: this.date(document.expires_on) },
        { label: 'Fichier', value: 'Justificatif privé accessible aux administrateurs' },
      ],
      related: [],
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
