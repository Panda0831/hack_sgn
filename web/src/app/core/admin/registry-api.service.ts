import { HttpClient, HttpHeaders, HttpParams } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { defer, EMPTY, expand, Observable, reduce } from 'rxjs';
import {
  Assignment,
  AuthorityReport,
  DocumentType,
  DriverProfile,
  Inspection,
  IssuedDocument,
  OfficialDocumentType,
  OwnerProfile,
  PublicQRVerification,
  QRCode,
  RegistryDocument,
  RegistryPage,
  Vehicle,
} from './registry-api.models';

const API = '/api/v1';

@Injectable({ providedIn: 'root' })
export class RegistryApiService {
  private readonly http = inject(HttpClient);

  owners(): Observable<OwnerProfile[]> {
    return this.all<OwnerProfile>('owners');
  }

  drivers(): Observable<DriverProfile[]> {
    return this.all<DriverProfile>('drivers');
  }

  vehicles(): Observable<Vehicle[]> {
    return this.all<Vehicle>('vehicles');
  }

  documents(): Observable<RegistryDocument[]> {
    return this.all<RegistryDocument>('documents');
  }

  assignments(): Observable<Assignment[]> {
    return this.all<Assignment>('assignments');
  }

  ownerPage(page = 1): Observable<RegistryPage<OwnerProfile>> {
    return this.page('owners', page);
  }

  driverPage(page = 1): Observable<RegistryPage<DriverProfile>> {
    return this.page('drivers', page);
  }

  vehiclePage(page = 1): Observable<RegistryPage<Vehicle>> {
    return this.page('vehicles', page);
  }

  documentPage(page = 1): Observable<RegistryPage<RegistryDocument>> {
    return this.page('documents', page);
  }

  assignmentPage(page = 1): Observable<RegistryPage<Assignment>> {
    return this.page('assignments', page);
  }

  owner(id: string): Observable<OwnerProfile> {
    return this.http.get<OwnerProfile>(`${API}/owners/${id}/`);
  }

  driver(id: string): Observable<DriverProfile> {
    return this.http.get<DriverProfile>(`${API}/drivers/${id}/`);
  }

  vehicle(id: string): Observable<Vehicle> {
    return this.http.get<Vehicle>(`${API}/vehicles/${id}/`);
  }

  document(id: string): Observable<RegistryDocument> {
    return this.http.get<RegistryDocument>(`${API}/documents/${id}/`);
  }

  documentFile(id: string): Observable<Blob> {
    return this.http.get(`${API}/documents/${id}/file/`, { responseType: 'blob' });
  }

  createOwner(payload: {
    first_name: string;
    last_name: string;
    cin: string;
    address: string;
    phone: string;
    photo: File;
  }): Observable<OwnerProfile> {
    const formData = new FormData();
    for (const [key, value] of Object.entries(payload)) {
      formData.set(key, value);
    }
    return this.http.post<OwnerProfile>(`${API}/owners/`, formData);
  }

  createDriver(payload: {
    first_name: string;
    last_name: string;
    cin: string;
    address: string;
    phone: string;
    photo: File;
  }): Observable<DriverProfile> {
    const formData = new FormData();
    for (const [key, value] of Object.entries(payload)) {
      formData.set(key, value);
    }
    return this.http.post<DriverProfile>(`${API}/drivers/`, formData);
  }

  createVehicle(payload: {
    registration_number: string;
    type: 'TUK_TUK' | 'CYCLO_POUSSE';
    owner_id: string;
    declared_zone: string;
    photo?: File;
  }): Observable<Vehicle> {
    const formData = new FormData();
    formData.set('registration_number', payload.registration_number);
    formData.set('type', payload.type);
    formData.set('owner_id', payload.owner_id);
    formData.set('declared_zone', payload.declared_zone);
    if (payload.photo) formData.set('photo', payload.photo);
    return this.http.post<Vehicle>(`${API}/vehicles/`, formData);
  }

  assignment(id: string): Observable<Assignment> {
    return this.http.get<Assignment>(`${API}/assignments/${id}/`);
  }

  vehicleQr(id: string): Observable<QRCode> {
    return this.http.get<QRCode>(`${API}/vehicles/${id}/qr/`);
  }

  driverQr(id: string): Observable<QRCode> {
    return this.http.get<QRCode>(`${API}/drivers/${id}/qr/`);
  }

  vehicleQrImage(id: string): Observable<Blob> {
    return this.http.get(`${API}/vehicles/${id}/qr/image/`, { responseType: 'blob' });
  }

  driverQrImage(id: string): Observable<Blob> {
    return this.http.get(`${API}/drivers/${id}/qr/image/`, { responseType: 'blob' });
  }

  verifyPublicQr(type: 'driver' | 'vehicle', token: string): Observable<PublicQRVerification> {
    return this.http.get<PublicQRVerification>(
      `${API}/qr/public/${type}/${encodeURIComponent(token)}/`,
    );
  }

  publicQrPhotoUrl(token: string): string {
    return `${API}/qr/public/drivers/${encodeURIComponent(token)}/photo/`;
  }

  inspections(page = 1): Observable<RegistryPage<Inspection>> {
    const params = new HttpParams().set('page', String(page)).set('page_size', '1');
    return this.http.get<RegistryPage<Inspection>>(`${API}/inspections/`, { params });
  }

  issuedDocuments(): Observable<IssuedDocument[]> {
    return this.all<IssuedDocument>('issued-documents');
  }

  authorityReports(): Observable<AuthorityReport[]> {
    return this.all<AuthorityReport>('authority-reports');
  }

  issueIssuedDocument(
    documentType: OfficialDocumentType,
    targetId: string,
    idempotencyKey: string,
  ): Observable<IssuedDocument> {
    const target =
      documentType === 'CAPACITY_CERTIFICATE' ? { driver_id: targetId } : { vehicle_id: targetId };
    return this.http.post<IssuedDocument>(
      `${API}/issued-documents/issue/`,
      { document_type: documentType, ...target },
      { headers: new HttpHeaders({ 'Idempotency-Key': idempotencyKey }) },
    );
  }

  downloadIssuedDocument(id: string): Observable<Blob> {
    return this.http.get(`${API}/issued-documents/${id}/download/`, { responseType: 'blob' });
  }

  revokeIssuedDocument(id: string, reason: string): Observable<IssuedDocument> {
    return this.http.post<IssuedDocument>(`${API}/issued-documents/${id}/revoke/`, { reason });
  }

  renewIssuedDocument(id: string, idempotencyKey: string): Observable<IssuedDocument> {
    return this.http.post<IssuedDocument>(
      `${API}/issued-documents/${id}/renew/`,
      {},
      { headers: new HttpHeaders({ 'Idempotency-Key': idempotencyKey }) },
    );
  }

  takeAuthorityReport(id: string): Observable<AuthorityReport> {
    return this.http.post<AuthorityReport>(`${API}/authority-reports/${id}/take/`, {});
  }

  decideAuthorityReport(
    id: string,
    decision: 'CONFIRM' | 'CLASSIFY',
    reason: string,
  ): Observable<AuthorityReport> {
    return this.http.post<AuthorityReport>(`${API}/authority-reports/${id}/decision/`, {
      decision,
      reason,
    });
  }

  validateOwner(id: string, decision: 'APPROVE' | 'REJECT', reason = '') {
    return this.http.post<OwnerProfile>(`${API}/owners/${id}/validate/`, { decision, reason });
  }

  createAssignment(payload: {
    vehicle_id: string;
    driver_id: string;
    starts_at: string;
    ends_at?: string | null;
  }): Observable<Assignment> {
    return this.http.post<Assignment>(`${API}/assignments/`, payload);
  }

  updateAssignment(
    id: string,
    payload: { starts_at?: string; ends_at?: string | null },
  ): Observable<Assignment> {
    return this.http.patch<Assignment>(`${API}/assignments/${id}/`, payload);
  }

  createDocument(payload: {
    vehicle_id?: string;
    driver_id?: string;
    owner_id?: string;
    type: DocumentType;
    expires_on: string;
    file: File;
  }): Observable<RegistryDocument> {
    const formData = new FormData();
    if (payload.vehicle_id) formData.set('vehicle_id', payload.vehicle_id);
    if (payload.driver_id) formData.set('driver_id', payload.driver_id);
    if (payload.owner_id) formData.set('owner_id', payload.owner_id);
    formData.set('type', payload.type);
    formData.set('expires_on', payload.expires_on);
    formData.set('file', payload.file);
    return this.http.post<RegistryDocument>(`${API}/documents/`, formData);
  }

  validateDriver(id: string, decision: 'APPROVE' | 'REJECT', reason = '') {
    return this.http.post<DriverProfile>(`${API}/drivers/${id}/validate/`, { decision, reason });
  }

  validateVehicle(id: string, decision: 'APPROVE' | 'REJECT', reason = '') {
    return this.http.post<Vehicle>(`${API}/vehicles/${id}/validate/`, { decision, reason });
  }

  validateDocument(id: string, decision: 'APPROVE' | 'REJECT', reason = '') {
    return this.http.post<RegistryDocument>(`${API}/documents/${id}/validate/`, {
      decision,
      reason,
    });
  }

  issueVehicleQr(id: string): Observable<QRCode> {
    return this.http.post<QRCode>(`${API}/vehicles/${id}/qr/`, {});
  }

  issueDriverQr(id: string): Observable<QRCode> {
    return this.http.post<QRCode>(`${API}/drivers/${id}/qr/`, {});
  }

  revokeQr(id: string, reason: string): Observable<{ id: string; revoked_at: string }> {
    return this.http.post<{ id: string; revoked_at: string }>(`${API}/qr/${id}/revoke/`, {
      reason,
    });
  }

  private page<T>(
    resource:
      | 'owners'
      | 'drivers'
      | 'vehicles'
      | 'documents'
      | 'assignments'
      | 'issued-documents'
      | 'authority-reports',
    page: number,
    pageSize = 20,
  ): Observable<RegistryPage<T>> {
    const params = new HttpParams().set('page', String(page)).set('page_size', String(pageSize));
    return this.http.get<RegistryPage<T>>(`${API}/${resource}/`, { params });
  }

  private all<T>(
    resource:
      | 'owners'
      | 'drivers'
      | 'vehicles'
      | 'documents'
      | 'assignments'
      | 'issued-documents'
      | 'authority-reports',
  ): Observable<T[]> {
    return defer(() => {
      let pageNumber = 1;
      return this.page<T>(resource, pageNumber, 100).pipe(
        expand((response) => (response.next ? this.page<T>(resource, ++pageNumber, 100) : EMPTY)),
        reduce((items, response) => [...items, ...response.results], [] as T[]),
      );
    });
  }
}
