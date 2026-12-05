import { StatusBar } from 'expo-status-bar';
import * as Network from 'expo-network';
import * as Location from 'expo-location';
import * as ImagePicker from 'expo-image-picker';
import * as FileSystem from 'expo-file-system/legacy';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Ionicons } from '@expo/vector-icons';
import {
  AccessibilityInfo,
  AppState,
  Animated,
  Alert,
  Image,
  type ColorValue,
  Pressable,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  useColorScheme,
  View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView, useSafeAreaInsets } from 'react-native-safe-area-context';
import { ControlDraft, Driver, InfractionCode, QueuedControl, QueuedReport, ReportReasonCode, ReportTargetType, ScanVerification, Screen, Vehicle } from './src/domain';
import { AgentLoginScreen } from './src/AgentLoginScreen';
import { ScanResultScreen } from './src/ScanResultScreen';
import {
  type AgentAccount,
  AuthRequestError,
  isApiConfigured,
  loginControlAgent,
  logoutControlAgent,
  restoreControlAgentSession,
} from './src/authService';
import { createQueuedControl, formatControlDate } from './src/mockControlService';
import { pushControl } from './src/controlService';
import { loadQueuedControls, loadQueuedReports, loadSyncSnapshot, saveQueuedControl, saveQueuedReport, saveSyncSnapshot } from './src/offlineStore';
import { verifyOfflinePair } from './src/offlineVerification';
import { extractSignedQrToken, getSignedQrSubjectType } from './src/qrToken';
import { notifySyncState, requestSyncNotificationPermission } from './src/syncNotifications';
import { TukTukRide } from './src/TukTukRide';
import { colors, radius, spacing, typeScale } from './src/theme';
import {
  createTrafficCount,
  getUnreadNotificationCount,
  listInspections,
  listNotifications,
  listTrafficCounts,
  markAllNotificationsRead,
  markNotificationRead,
  pullSyncSnapshot,
  pushAuthorityReport,
  analyzeFraud,
  uploadAuthorityReportEvidence,
  verifyQR,
  type Inspection,
  type FraudAnalysis,
  type NotificationItem,
  type TrafficCount,
  type TrafficLevel,
} from './src/policeService';

function createUuid() {
  return 'xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx'.replace(/[xy]/g, (character) => {
    const random = Math.floor(Math.random() * 16);
    const value = character === 'x' ? random : (random & 3) | 8;
    return value.toString(16);
  });
}

const infractionOptions: { code: InfractionCode; label: string; detail: string }[] = [
  { code: 'sans_autorisation', label: 'Autorisation manquante', detail: 'Le titre ne peut pas être présenté.' },
  { code: 'surcharge', label: 'Surcharge', detail: 'Nombre de passagers supérieur à la capacité.' },
  { code: 'document_absent', label: 'Document absent', detail: 'Un document requis n’a pas été présenté.' },
];

export default function App() {
  return (
    <SafeAreaProvider>
      <AppContent />
    </SafeAreaProvider>
  );
}

function AppContent() {
  const insets = useSafeAreaInsets();
  const [screen, setScreen] = useState<Screen>('home');
  const [agent, setAgent] = useState<AgentAccount | null>(null);
  const [isHydratingSession, setIsHydratingSession] = useState(true);
  const [authError, setAuthError] = useState<string | null>(null);
  const [vehicle, setVehicle] = useState<Vehicle | null>(null);
  const [driver, setDriver] = useState<Driver | null>(null);
  const [verification, setVerification] = useState<ScanVerification | undefined>(undefined);
  const [fraudAnalysis, setFraudAnalysis] = useState<FraudAnalysis | undefined>(undefined);
  const [vehicleTokenInput, setVehicleTokenInput] = useState('');
  const [driverTokenInput, setDriverTokenInput] = useState('');
  const [infractions, setInfractions] = useState<InfractionCode[]>([]);
  const [note, setNote] = useState('');
  const [queue, setQueue] = useState<QueuedControl[]>([]);
  const [reportQueue, setReportQueue] = useState<QueuedReport[]>([]);
  const [reportTargetType, setReportTargetType] = useState<ReportTargetType>('VEHICLE');
  const [reportReason, setReportReason] = useState<ReportReasonCode>('DOCUMENT');
  const [reportDescription, setReportDescription] = useState('');
  const [reportEvidence, setReportEvidence] = useState<QueuedReport['evidence']>([]);
  const [selectedControlId, setSelectedControlId] = useState<string | null>(null);
  const [loadingLabel, setLoadingLabel] = useState<string | null>(null);
  const [showTransitionRide, setShowTransitionRide] = useState(false);
  const [reduceMotion, setReduceMotion] = useState(false);
  const savingRef = useRef(false);
  const reconnectSyncRef = useRef(false);
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [trafficCounts, setTrafficCounts] = useState<TrafficCount[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [inspectionHistory, setInspectionHistory] = useState<Inspection[]>([]);
  const [syncSnapshotAt, setSyncSnapshotAt] = useState<string | null>(null);
  const [syncSnapshot, setSyncSnapshot] = useState<Awaited<ReturnType<typeof loadSyncSnapshot>>>(null);
  const firstScreenRef = useRef(true);
  const screenProgress = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    let active = true;
    restoreControlAgentSession()
      .then((account) => {
        if (active) setAgent(account);
      })
      .catch((error: unknown) => {
        if (active) setAuthError(error instanceof Error ? error.message : 'Impossible de restaurer la session.');
      })
      .finally(() => {
        if (active) setIsHydratingSession(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!agent) return;
    let active = true;
    void Promise.all([
      getUnreadNotificationCount().then((value) => active && setUnreadNotifications(value.count)).catch(() => undefined),
      loadSyncSnapshot(agent).then((snapshot) => {
        if (active && snapshot) {
          setSyncSnapshot(snapshot);
          setSyncSnapshotAt(snapshot.snapshot_at);
        }
      }).catch(() => undefined),
      loadQueuedControls(agent).then((controls) => active && setQueue(controls)).catch(() => undefined),
      loadQueuedReports(agent).then((reports) => active && setReportQueue(reports)).catch(() => undefined),
    ]);
    const refreshSnapshot = async () => {
      if (reconnectSyncRef.current) return;
      reconnectSyncRef.current = true;
      try {
        const snapshot = await pullSyncSnapshot();
        await saveSyncSnapshot(agent, snapshot);
        if (active) {
          setSyncSnapshot(snapshot);
          setSyncSnapshotAt(snapshot.snapshot_at);
        }
        const controls = await loadQueuedControls(agent);
        if (active) setQueue(controls);
        for (const control of controls) {
          if (control.syncState !== 'pending' || !control.vehicle.qrToken || !control.driver.qrToken || !control.location) continue;
          try {
            const result = await pushControl(control);
            const updated = result.status === 'ACCEPTED' || result.status === 'DUPLICATE'
              ? { ...control, syncState: 'accepted' as const, syncError: undefined }
              : { ...control, syncError: result.reason_code ?? 'Le serveur a refusé le contrôle.' };
            await saveQueuedControl(agent, updated);
            if (active) setQueue((current) => current.map((item) => item.id === updated.id ? updated : item));
            if (updated.syncState === 'accepted') {
              void notifySyncState('Contrôle synchronisé', 'Le serveur a confirmé la réception du contrôle.').catch(() => undefined);
            } else if (updated.syncError) {
              void notifySyncState('Contrôle à vérifier', updated.syncError).catch(() => undefined);
            }
          } catch (error) {
            const updated = { ...control, syncError: error instanceof Error ? error.message : 'Échec de la reprise.' };
            await saveQueuedControl(agent, updated).catch(() => undefined);
            if (active) setQueue((current) => current.map((item) => item.id === updated.id ? updated : item));
            void notifySyncState('Synchronisation en attente', updated.syncError ?? 'Le contrôle sera réessayé à la prochaine connexion.').catch(() => undefined);
            break;
          }
        }
        const reports = await loadQueuedReports(agent);
        if (active) setReportQueue(reports);
        for (const report of reports) {
          if (report.syncState === 'pending' || report.evidenceSyncState === 'pending') {
            await syncQueuedReport(report, false);
          }
        }
      } catch {
        // Keep the last verified snapshot available when the device is offline.
      } finally {
        reconnectSyncRef.current = false;
      }
    };
    void refreshSnapshot();
    const subscription = AppState.addEventListener('change', (state) => {
      if (state === 'active') void refreshSnapshot();
    });
    const networkSubscription = Network.addNetworkStateListener((state) => {
      if (state.isConnected && state.isInternetReachable !== false) void refreshSnapshot();
    });
    return () => {
      active = false;
      subscription.remove();
      networkSubscription.remove();
    };
  }, [agent]);

  useEffect(() => {
    AccessibilityInfo.isReduceMotionEnabled().then(setReduceMotion);
    const subscription = AccessibilityInfo.addEventListener('reduceMotionChanged', setReduceMotion);
    return () => subscription.remove();
  }, []);

  useEffect(() => {
    if (firstScreenRef.current) {
      firstScreenRef.current = false;
      return;
    }

    if (reduceMotion) {
      setShowTransitionRide(false);
      screenProgress.setValue(1);
      return;
    }

    setShowTransitionRide(true);
    screenProgress.stopAnimation();
    screenProgress.setValue(0);
    Animated.timing(screenProgress, {
      toValue: 1,
      duration: 220,
      useNativeDriver: true,
    }).start();
  }, [reduceMotion, screen, screenProgress]);

  const finishTransitionRide = useCallback(() => setShowTransitionRide(false), []);

  function navigate(nextScreen: Screen) {
    setLoadingLabel(null);
    savingRef.current = false;
    setScreen(nextScreen);
  }

  async function refreshEndpointData() {
    try {
      const [unread, traffic, notificationsPage, inspectionsPage] = await Promise.all([
        getUnreadNotificationCount(),
        listTrafficCounts(1, 20),
        listNotifications(1, 20),
        listInspections(1, 20),
      ]);
      setUnreadNotifications(unread.count);
      setTrafficCounts(traffic.results);
      setNotifications(notificationsPage.results);
      setInspectionHistory(inspectionsPage.results);
    } catch (error) {
      Alert.alert('Données indisponibles', error instanceof Error ? error.message : 'Impossible de charger les données.');
    }
  }

  async function signIn(email: string, password: string) {
    setAuthError(null);
    setLoadingLabel('Connexion au serveur…');
    try {
      const account = await loginControlAgent(email, password);
      setAgent(account);
      setShowTransitionRide(true);
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : 'La connexion a échoué. Réessaie.');
    } finally {
      setLoadingLabel(null);
    }
  }

  function openSettings() {
    if (!agent) return;
    Alert.alert(
      'Paramètres',
      `${agent.email}\nHabilitation : ${agent.role === 'POLICE' ? 'Agent de contrôle' : agent.role}${queue.length ? `\n\n${queue.length} contrôle(s) sont conservés sur cet appareil, y compris après déconnexion.` : ''}`,
      [
        { text: 'Fermer', style: 'cancel' },
        {
          text: 'Activer les alertes de synchro',
          onPress: () => {
            void requestSyncNotificationPermission()
              .then((enabled) => Alert.alert(
                enabled ? 'Alertes activées' : 'Permission refusée',
                enabled
                  ? 'Tu recevras une alerte locale quand un contrôle sera synchronisé ou bloqué.'
                  : 'Tu peux autoriser les notifications dans les réglages de l’appareil.',
              ))
              .catch(() => Alert.alert('Alertes indisponibles', 'Impossible de configurer les notifications sur cet appareil.'));
          },
        },
        {
          text: 'Déconnexion',
          style: 'destructive',
          onPress: () => {
            void logoutControlAgent().then(() => {
              setAgent(null);
              setQueue([]);
              setAuthError(null);
            }).catch(() => setAuthError('Impossible de supprimer la session sécurisée.'));
          },
        },
      ],
    );
  }

  const selectedControl = queue.find((item) => item.id === selectedControlId) ?? null;
  const pendingCount = queue.filter((item) => item.syncState === 'pending').length;
  const pendingReportCount = reportQueue.filter((item) => item.syncState === 'pending' || item.evidenceSyncState === 'pending').length;

  function startControl() {
    savingRef.current = false;
    setVehicle(null);
    setDriver(null);
    setVerification(undefined);
    setFraudAnalysis(undefined);
    setVehicleTokenInput('');
    setDriverTokenInput('');
    setInfractions([]);
    setNote('');
    navigate('scanVehicle');
  }

  async function submitVehicleToken(token: string) {
    if (!token.trim()) return Alert.alert('Jeton requis', 'Collez le QR du véhicule.');
    const signedToken = extractSignedQrToken(token, 'vehicle');
    const signedType = getSignedQrSubjectType(signedToken);
    if (signedType !== 'vehicle') {
      return Alert.alert(
        'QR véhicule incorrect',
        signedType === 'driver'
          ? 'Ce QR est signé pour un chauffeur. Scannez le sticker du véhicule.'
          : 'Ce QR ne contient pas un jeton officiel Mobi’501 lisible.',
      );
    }
    setVehicleTokenInput(signedToken);
    setVehicle({ id: 'pending-vehicle', code: 'QR véhicule', type: 'Tuk-tuk', color: 'Inconnu', plate: 'À vérifier', zone: 'Inconnue', qrToken: signedToken });
    navigate('vehicleScanConfirmation');
  }

  async function submitDriverToken(token: string) {
    if (!token.trim()) return Alert.alert('Jeton requis', 'Collez le QR du conducteur.');
    if (!vehicle) return;
    const signedToken = extractSignedQrToken(token, 'driver');
    const signedType = getSignedQrSubjectType(signedToken);
    if (signedType !== 'driver') {
      return Alert.alert(
        'QR chauffeur incorrect',
        signedType === 'vehicle'
          ? 'Ce QR est signé pour un véhicule. Scannez le badge du chauffeur.'
          : 'Ce QR ne contient pas un jeton officiel Mobi’501 lisible.',
      );
    }
    setLoadingLabel('Vérification des QR…');
    try {
      const result = await verifyQR(vehicle.qrToken ?? '', signedToken);
      setLoadingLabel('Analyse des anomalies…');
      let coordinates: { longitude: number; latitude: number } | undefined;
      try {
        const permission = await Location.requestForegroundPermissionsAsync();
        if (permission.granted) {
          const position = await Location.getCurrentPositionAsync({
            accuracy: Location.Accuracy.Balanced,
          });
          coordinates = {
            longitude: position.coords.longitude,
            latitude: position.coords.latitude,
          };
        }
      } catch {
        coordinates = undefined;
      }
      try {
        const analysis = await analyzeFraud({
          vehicle_token: vehicle.qrToken ?? '',
          driver_token: signedToken,
          observed_at: result.checked_at,
          ...coordinates,
        });
        setFraudAnalysis(analysis);
      } catch {
        setFraudAnalysis({
          id: null,
          status: 'UNAVAILABLE',
          answer: 'L’analyse MobiFraud est indisponible. Le contrôle QR reste valide.',
          severity: 'NONE',
          findings: [],
          sources: [],
          limitations: [
            'L’analyse n’a pas pu être produite pendant le scan.',
            'Vous pouvez joindre le contrôle à un signalement pour une analyse ultérieure.',
          ],
        });
      }
      const registeredVehicle = result.vehicle_id
        ? syncSnapshot?.vehicles.find((item) => item.id === result.vehicle_id)
        : undefined;
      const registeredDriver = result.driver_id
        ? syncSnapshot?.drivers.find((item) => item.id === result.driver_id)
        : undefined;
      setVehicle({
        ...vehicle,
        id: result.vehicle_id ?? vehicle.id,
        code: result.vehicle_id?.slice(0, 8) ?? vehicle.code,
        type: registeredVehicle
          ? registeredVehicle.type === 'CYCLO_POUSSE'
            ? 'Cyclo-pousse'
            : 'Tuk-tuk'
          : 'À identifier',
        plate: registeredVehicle?.registration_number ?? 'À synchroniser',
        status: registeredVehicle
          ? registeredVehicle.status === 'ACTIVE'
            ? 'ACTIVE'
            : 'SUSPENDED'
          : undefined,
        isCompliant: registeredVehicle?.is_compliant,
      });
      setDriver({
        id: result.driver_id ?? 'unknown-driver',
        displayName: 'Conducteur vérifié',
        cardNumber: result.driver_id ? result.driver_id.slice(0, 8) : 'QR inconnu',
        certificate: registeredDriver?.status !== undefined && registeredDriver.status !== 'ACTIVE'
          ? 'Suspendu'
          : result.result === 'COMPLIANT' ? 'Valide' : 'À renouveler',
        status: registeredDriver
          ? registeredDriver.status === 'ACTIVE' ? 'ACTIVE' : 'SUSPENDED'
          : undefined,
        qrToken: signedToken,
      });
      setVerification({ result: result.result, source: 'server', checkedAt: result.checked_at, reasonCodes: result.reason_codes });
      navigate('result');
    } catch (error) {
      if (error instanceof AuthRequestError && error.status === null && syncSnapshot && vehicle.qrToken) {
        try {
          const local = await verifyOfflinePair(vehicle.qrToken, signedToken, syncSnapshot);
          const localVehicle: Vehicle = {
            id: local.vehicle.id,
            code: local.vehicle.id.slice(0, 8),
            type: local.vehicle.type === 'CYCLO_POUSSE' ? 'Cyclo-pousse' : 'Tuk-tuk',
            color: 'Inconnu',
            plate: local.vehicle.registration_number,
            zone: 'Inconnue',
            status: local.vehicle.status === 'ACTIVE' ? 'ACTIVE' : 'SUSPENDED',
            isCompliant: local.vehicle.is_compliant,
            qrToken: vehicle.qrToken,
          };
          const localDriver: Driver = {
            id: local.driver.id,
            displayName: `Conducteur ${local.driver.id.slice(0, 8)}`,
            cardNumber: local.driver.id.slice(0, 8),
            certificate: local.driver.status === 'ACTIVE' ? 'Valide' : 'Suspendu',
            status: local.driver.status === 'ACTIVE' ? 'ACTIVE' : 'SUSPENDED',
            qrToken: signedToken,
          };
          setVehicle(localVehicle);
          setDriver(localDriver);
          setVerification(local.verification);
          setFraudAnalysis({
            id: null,
            status: 'UNAVAILABLE',
            answer: 'Analyse MobiFraud indisponible hors ligne.',
            severity: 'NONE',
            findings: [],
            sources: [],
            limitations: [
              'Le scan hors ligne ne peut pas consulter les anomalies récentes du registre.',
              'Les signalements synchronisés seront analysés côté serveur.',
            ],
          });
          navigate('result');
          return;
        } catch (localError) {
          const reason = localError instanceof Error ? localError.message : '';
          const explanation: Record<string, string> = {
            INVALID_TOKEN: 'Le QR est illisible ou ne respecte pas le format officiel.',
            INVALID_SIGNATURE: 'La signature du QR ne peut pas être confirmée.',
            UNKNOWN_KEY: 'La clé publique nécessaire n’est pas dans le cache.',
            UNKNOWN_QR: 'Ce QR ne correspond pas au registre téléchargé.',
            REVOKED_QR: 'Ce QR a été révoqué.',
            WRONG_SUBJECT_TYPE: 'Les QR véhicule et conducteur sont inversés.',
          };
          Alert.alert('Vérification hors ligne impossible', explanation[reason] ?? 'Le cache du registre est absent ou inutilisable.');
          return;
        }
      }
      Alert.alert('Vérification impossible', error instanceof Error ? error.message : 'Réessaie.');
    } finally {
      setLoadingLabel(null);
    }
  }

  function toggleInfraction(code: InfractionCode) {
    setInfractions((current) =>
      current.includes(code) ? current.filter((item) => item !== code) : [...current, code],
    );
  }

  async function saveControl() {
    if (!vehicle || !driver || savingRef.current) return;
    savingRef.current = true;
    setLoadingLabel('Obtention de la position…');
    let location: { longitude: number; latitude: number } | undefined;
    try {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (!permission.granted) {
        throw new Error('Autorisez l’accès à la position pour enregistrer ce contrôle géolocalisé.');
      }
      const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
      location = { longitude: position.coords.longitude, latitude: position.coords.latitude };
    } catch (error) {
      savingRef.current = false;
      Alert.alert(
        'Position GPS requise',
        error instanceof Error ? error.message : 'Impossible de récupérer la position du téléphone.',
      );
      return;
    } finally {
      setLoadingLabel(null);
    }

    const draft: ControlDraft = { vehicle, driver, infractions, note: note.trim(), location };
    const created = {
      ...createQueuedControl(draft),
      id: createUuid(),
      syncError: location ? undefined : 'Position GPS requise pour synchroniser ce contrôle.',
    };
    if (!agent) return;
    setLoadingLabel('Enregistrement du contrôle…');
    try {
      await saveQueuedControl(agent, created);
      setQueue((current) => [created, ...current]);
      setSelectedControlId(created.id);
      navigate('controlDetail');
      if (created.vehicle.qrToken && created.driver.qrToken && created.location) {
        void syncControl(created.id);
      } else {
        void notifySyncState('Contrôle conservé sur l’appareil', 'Une position GPS et deux QR vérifiés sont requis pour l’envoi.').catch(() => undefined);
      }
    } catch (error) {
      Alert.alert('Enregistrement impossible', error instanceof Error ? error.message : 'Le contrôle n’a pas pu être conservé sur cet appareil.');
    } finally {
      setLoadingLabel(null);
    }
  }

  async function readNotification(id: string) {
    await markNotificationRead(id);
    setNotifications((current) => current.map((item) => item.id === id ? { ...item, read_at: new Date().toISOString() } : item));
    setUnreadNotifications((count) => Math.max(0, count - 1));
  }

  async function readAllNotifications() {
    const result = await markAllNotificationsRead();
    setUnreadNotifications(0);
    setNotifications((current) => current.map((item) => ({ ...item, read_at: item.read_at ?? new Date().toISOString() })));
    if (!result.updated_count) await refreshEndpointData();
  }

  async function submitTrafficObservation(trafficLevel: TrafficLevel, note: string) {
    setLoadingLabel('Enregistrement de l’observation…');
    try {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (!permission.granted) throw new Error('Autorisez la position pour enregistrer l’observation.');
      const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
      await createTrafficCount({
        started_at: new Date().toISOString(),
        traffic_level: trafficLevel,
        note: note.trim(),
        location: { type: 'Point', coordinates: [position.coords.longitude, position.coords.latitude] },
      });
      await refreshEndpointData();
      Alert.alert('Observation enregistrée', 'Le niveau de trafic et la position ont été envoyés.');
    } catch (error) {
      Alert.alert('Observation non enregistrée', error instanceof Error ? error.message : 'Échec de l’envoi.');
    } finally {
      setLoadingLabel(null);
    }
  }

  async function syncControl(controlId: string) {
    const control = queue.find((item) => item.id === controlId);
    if (!control) return;
    setLoadingLabel('Envoi du contrôle…');
    try {
      const result = await pushControl(control);
      if (result.status === 'ACCEPTED' || result.status === 'DUPLICATE') {
        const updated = { ...control, syncState: 'accepted' as const, syncError: undefined };
        setQueue((current) => current.map((item) => item.id === controlId ? updated : item));
        if (agent) await saveQueuedControl(agent, updated);
        void notifySyncState('Contrôle synchronisé', 'Le serveur a confirmé la réception du contrôle.').catch(() => undefined);
      } else {
        const updated = { ...control, syncError: result.reason_code ?? 'Le serveur a refusé le contrôle.' };
        setQueue((current) => current.map((item) => item.id === controlId ? updated : item));
        if (agent) await saveQueuedControl(agent, updated);
        void notifySyncState('Contrôle à vérifier', updated.syncError ?? 'Le serveur a refusé le contrôle.').catch(() => undefined);
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Échec de la synchronisation.';
      const updated = { ...control, syncError: message };
      setQueue((current) => current.map((item) => item.id === controlId ? updated : item));
      if (agent) await saveQueuedControl(agent, updated).catch(() => undefined);
      void notifySyncState('Synchronisation en attente', message).catch(() => undefined);
      Alert.alert('Contrôle non envoyé', message);
    } finally {
      setLoadingLabel(null);
    }
  }

  async function syncQueuedReport(report: QueuedReport, notify = true) {
    if (!agent) return;
    let current = report;
    try {
      if (current.syncState === 'pending') {
        const result = await pushAuthorityReport(current);
        if ((result.status !== 'ACCEPTED' && result.status !== 'DUPLICATE') || !result.report_id) {
          current = { ...current, syncError: result.reason_code ?? 'Le serveur a refusé le signalement.' };
          await saveQueuedReport(agent, current);
          setReportQueue((items) => items.map((item) => item.client_id === current.client_id ? current : item));
          return;
        }
        current = { ...current, report_id: result.report_id, syncState: 'accepted', syncError: undefined };
        await saveQueuedReport(agent, current);
        setReportQueue((items) => items.map((item) => item.client_id === current.client_id ? current : item));
        if (notify) void notifySyncState('Signalement transmis', 'La mairie a reçu le signalement.').catch(() => undefined);
      }
      if (current.report_id && current.evidenceSyncState === 'pending') {
        await uploadAuthorityReportEvidence(current.report_id, current.evidence);
        await Promise.all(current.evidence.map((file) => FileSystem.deleteAsync(file.uri, { idempotent: true }).catch(() => undefined)));
        current = { ...current, evidence: [], evidenceSyncState: 'accepted', syncError: undefined };
        await saveQueuedReport(agent, current);
        if (notify) void notifySyncState('Preuves envoyées', 'Le signalement et ses preuves privées sont synchronisés.').catch(() => undefined);
      }
      setReportQueue((items) => items.map((item) => item.client_id === current.client_id ? current : item));
    } catch (error) {
      current = { ...current, syncError: error instanceof Error ? error.message : 'Échec de synchronisation du signalement.' };
      await saveQueuedReport(agent, current).catch(() => undefined);
      setReportQueue((items) => items.map((item) => item.client_id === current.client_id ? current : item));
      if (notify) void notifySyncState('Signalement en attente', current.syncError ?? 'Il sera renvoyé à la prochaine connexion.').catch(() => undefined);
    }
  }

  function startReport() {
    setReportTargetType('VEHICLE');
    const findingCodes = new Set(fraudAnalysis?.findings.map((finding) => finding.code) ?? []);
    setReportReason(
      findingCodes.has('POSSIBLE_QR_COPY') || findingCodes.has('QR_INTEGRITY')
        ? 'QR'
        : findingCodes.has('DUPLICATE_CIN')
          || findingCodes.has('DUPLICATE_VEHICLE_NUMBER')
          || findingCodes.has('REUSED_DOCUMENT_FILE')
          ? 'DUPLICATE'
          : findingCodes.has('ASSOCIATION_MISMATCH')
            || findingCodes.has('OVERLAPPING_ASSIGNMENT')
          ? 'ASSOCIATION'
          : 'DOCUMENT',
    );
    setReportDescription('');
    setReportEvidence([]);
    navigate('newReport');
  }

  function removeReportEvidence(uri: string) {
    setReportEvidence((items) => items.filter((item) => item.uri !== uri));
    void FileSystem.deleteAsync(uri, { idempotent: true }).catch(() => undefined);
  }

  async function pickReportEvidence() {
    const permission = await ImagePicker.requestMediaLibraryPermissionsAsync();
    if (!permission.granted) {
      Alert.alert('Accès aux photos requis', 'Autorisez l’accès aux photos pour joindre une preuve au signalement.');
      return;
    }
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ['images'],
      allowsMultipleSelection: true,
      selectionLimit: Math.max(1, 3 - reportEvidence.length),
      preferredAssetRepresentationMode: ImagePicker.UIImagePickerPreferredAssetRepresentationMode.Compatible,
      quality: 0.72,
    });
    if (result.canceled || !result.assets.length) return;
    const root = FileSystem.documentDirectory;
    if (!root) throw new Error('Stockage local indisponible.');
    const folder = `${root}authority-reports/`;
    await FileSystem.makeDirectoryAsync(folder, { intermediates: true });
    const copied = await Promise.all(result.assets.slice(0, 3 - reportEvidence.length).map(async (asset) => {
      const type = asset.mimeType ?? 'image/jpeg';
      if (type !== 'image/jpeg' && type !== 'image/png') {
        throw new Error('Choisissez une photo JPEG ou PNG.');
      }
      const extension = type === 'image/png' ? 'png' : 'jpg';
      const name = `${createUuid()}.${extension}`;
      const uri = `${folder}${name}`;
      await FileSystem.copyAsync({ from: asset.uri, to: uri });
      const info = await FileSystem.getInfoAsync(uri);
      if (!info.exists || (info.size ?? 0) > 5 * 1024 * 1024) {
        await FileSystem.deleteAsync(uri, { idempotent: true });
        throw new Error('Chaque preuve doit faire 5 Mo maximum.');
      }
      return { uri, name, type };
    }));
    setReportEvidence((current) => [...current, ...copied].slice(0, 3));
  }

  async function submitAuthorityReport() {
    if (!vehicle || !driver) return;
    const target = reportTargetType === 'VEHICLE' ? vehicle : driver;
    if (!target?.id || target.id.startsWith('pending-') || target.id === 'unknown-driver') {
      Alert.alert('Cible à vérifier', 'Un QR du registre doit être scanné avant de créer le signalement.');
      return;
    }
    if (!reportDescription.trim()) {
      Alert.alert('Description requise', 'Décrivez les faits observés.');
      return;
    }
    if (!agent) return;
    setLoadingLabel('Obtention de la position…');
    try {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (!permission.granted) throw new Error('La position est nécessaire pour enregistrer le signalement.');
      const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
      const created: QueuedReport = {
        client_id: createUuid(),
        target_type: reportTargetType,
        target_id: target.id,
        reason_code: reportReason,
        description: reportDescription.trim(),
        location: { type: 'Point', coordinates: [position.coords.longitude, position.coords.latitude] },
        inspection_id: null,
        context_vehicle_id: vehicle.id.startsWith('pending-') ? null : vehicle.id,
        context_driver_id: driver.id === 'unknown-driver' ? null : driver.id,
        observed_at: verification?.checkedAt ?? new Date().toISOString(),
        fraud_run_id: fraudAnalysis?.status === 'SUCCEEDED' ? fraudAnalysis.id : null,
        evidence: reportEvidence,
        syncState: 'pending',
        evidenceSyncState: reportEvidence.length ? 'pending' : 'accepted',
        createdAt: new Date().toISOString(),
      };
      await saveQueuedReport(agent, created);
      setReportQueue((current) => [created, ...current]);
      navigate('queue');
      void syncQueuedReport(created);
    } catch (error) {
      Alert.alert('Signalement conservé localement', error instanceof Error ? error.message : 'Impossible d’enregistrer le signalement.');
    } finally {
      setLoadingLabel(null);
    }
  }

  function openControl(control: QueuedControl) {
    setSelectedControlId(control.id);
    navigate('controlDetail');
  }

  return (
    <SafeAreaView edges={['top', 'left', 'right']} style={styles.safeArea}>
      <StatusBar style="auto" />
      <View style={styles.appShell}>
        {agent || isHydratingSession ? (
          <View style={styles.topBar}>
            <View style={styles.topBarLogoFrame}>
              <Image source={require('./assets/logo.jpg')} style={styles.topBarLogo} accessibilityLabel="Logo Mobi’501" />
            </View>
            <View style={styles.topBarTitleWrap}>
              <Text style={styles.topBarTitle}>Mobi’501</Text>
              <Text style={styles.topBarSubtitle}>Agent de contrôle</Text>
            </View>
            {agent ? (
              <Pressable
                style={({ pressed }) => [styles.settingsButton, pressed && styles.iconPressed]}
                onPress={openSettings}
                accessibilityRole="button"
                accessibilityLabel="Paramètres et déconnexion"
                hitSlop={6}
              >
                <AppIcon name="settings-outline" size={21} tone="secondary" />
              </Pressable>
            ) : null}
          </View>
        ) : null}

        {isHydratingSession ? (
          <View style={styles.sessionLoading}>
            <TukTukRide mode="loading" label="Vérification de la session…" reduceMotion={reduceMotion} />
          </View>
        ) : agent ? (
          <Animated.ScrollView
            contentContainerStyle={[styles.content, { paddingBottom: insets.bottom + spacing.xl }]}
            keyboardShouldPersistTaps="handled"
            style={{ opacity: screenProgress, transform: [{ translateY: screenProgress.interpolate({ inputRange: [0, 1], outputRange: [4, 0] }) }] }}
          >
            {screen === 'home' && (
              <HomeScreen
                isControlAgent={agent.role === 'POLICE'}
                pendingCount={pendingCount + pendingReportCount}
                syncSnapshotAt={syncSnapshotAt}
                onStart={startControl}
                onOpenQueue={() => navigate('queue')}
              />
            )}
            {screen === 'traffic' && <TrafficScreen counts={trafficCounts} onSubmit={submitTrafficObservation} onRefresh={refreshEndpointData} onBack={() => navigate('home')} />}
            {screen === 'notifications' && <NotificationsScreen items={notifications} unreadCount={unreadNotifications} onRead={readNotification} onReadAll={readAllNotifications} onRefresh={refreshEndpointData} onBack={() => navigate('home')} />}
            {screen === 'inspectionHistory' && <InspectionHistoryScreen items={inspectionHistory} onRefresh={refreshEndpointData} onBack={() => navigate('home')} />}
            {screen === 'scanVehicle' && <ScanScreen kind="vehicle" onSubmitToken={submitVehicleToken} onBack={() => navigate('home')} />}
            {screen === 'vehicleScanConfirmation' && vehicle && (
              <VehicleScanConfirmationScreen onContinue={() => navigate('scanDriver')} onRescan={() => navigate('scanVehicle')} />
            )}
            {screen === 'scanDriver' && (
              <ScanScreen
                kind="driver"
                scannedItem={vehicle ? `${vehicle.type} · ${vehicle.code}` : undefined}
                onSubmitToken={submitDriverToken}
                onBack={() => navigate('scanVehicle')}
              />
            )}
            {screen === 'result' && vehicle && driver && (
              <ScanResultScreen
                vehicle={vehicle}
                driver={driver}
                verification={verification}
                fraudAnalysis={fraudAnalysis}
                onRescan={() => navigate('scanVehicle')}
                onContinue={() => navigate('newControl')}
                onReport={vehicle.qrToken && driver.qrToken ? startReport : undefined}
              />
            )}
            {screen === 'newReport' && vehicle && driver && (
              <AuthorityReportScreen
                targetType={reportTargetType}
                onTargetType={setReportTargetType}
                vehicleLabel={vehicle.plate || vehicle.code}
                driverLabel={driver.displayName}
                fraudAnalysis={fraudAnalysis}
                reason={reportReason}
                onReason={setReportReason}
                description={reportDescription}
                onDescription={setReportDescription}
                evidence={reportEvidence}
                onPickEvidence={() => void pickReportEvidence().catch((error) => Alert.alert('Photos indisponibles', error instanceof Error ? error.message : 'Réessaie.'))}
                onRemoveEvidence={removeReportEvidence}
                onSubmit={() => void submitAuthorityReport()}
                onBack={() => navigate('result')}
                busy={loadingLabel !== null}
              />
            )}
            {screen === 'newControl' && (
              <NewControlScreen
                infractions={infractions}
                note={note}
                onToggle={toggleInfraction}
                onNoteChange={setNote}
                onSave={saveControl}
                onBack={() => navigate('result')}
              />
            )}
            {screen === 'queue' && (
              <QueueScreen
                queue={queue}
                reports={reportQueue}
                onOpen={openControl}
                onSync={syncControl}
                onSyncReport={(report) => void syncQueuedReport(report)}
                onStart={startControl}
              />
            )}
            {screen === 'controlDetail' && selectedControl && (
              <ControlDetailScreen
                control={selectedControl}
                onBack={() => navigate('queue')}
                onAcknowledge={() => syncControl(selectedControl.id)}
              />
            )}
          </Animated.ScrollView>
        ) : (
          <AgentLoginScreen configured={isApiConfigured()} error={authError} bottomInset={insets.bottom} onSubmit={signIn} />
        )}

        {agent && (screen === 'home' || screen === 'queue' || screen === 'traffic' || screen === 'notifications' || screen === 'inspectionHistory') && (
          <View style={[styles.bottomNav, { paddingBottom: Math.max(insets.bottom, spacing.xs) }]}>
            <NavButton icon="scan-outline" activeIcon="scan" label="Contrôle" active={screen === 'home'} onPress={() => navigate('home')} />
            <NavButton icon="speedometer-outline" activeIcon="speedometer" label="Trafic" active={screen === 'traffic'} onPress={() => { void refreshEndpointData(); navigate('traffic'); }} />
            <NavButton icon="document-text-outline" activeIcon="document-text" label="Historique" active={screen === 'inspectionHistory'} onPress={() => { void refreshEndpointData(); navigate('inspectionHistory'); }} />
            <NavButton icon="notifications-outline" activeIcon="notifications" label="Alertes" badge={unreadNotifications || undefined} active={screen === 'notifications'} onPress={() => { void refreshEndpointData(); navigate('notifications'); }} />
          </View>
        )}
        {(loadingLabel || showTransitionRide) && (
          <View
            style={styles.rideOverlay}
            accessibilityViewIsModal
            onStartShouldSetResponder={() => true}
          >
            <View style={styles.rideCard}>
              <TukTukRide
                key={loadingLabel ?? `transition-${screen}`}
                mode={loadingLabel ? 'loading' : 'transition'}
                label={loadingLabel ?? undefined}
                reduceMotion={reduceMotion}
                onFinished={loadingLabel ? undefined : finishTransitionRide}
              />
            </View>
          </View>
        )}
      </View>
    </SafeAreaView>
  );
}

function HomeScreen({ isControlAgent, pendingCount, syncSnapshotAt, onStart, onOpenQueue }: { isControlAgent: boolean; pendingCount: number; syncSnapshotAt: string | null; onStart: () => void; onOpenQueue: () => void }) {
  const isDark = useColorScheme() === 'dark';
  return (
    <>
      <View style={styles.heroCard}>
        <View style={styles.heroTopline}>
          <View style={styles.heroKicker}>
            <View style={styles.heroKickerIcon}><AppIcon name="shield-checkmark" size={15} tone="inverse" /></View>
            <Text style={styles.heroKickerText}>POSTE TERRAIN</Text>
          </View>
          <View style={styles.livePill} accessibilityLabel="Poste actif">
            <Text style={styles.livePillText}>ACTIF</Text>
          </View>
        </View>
        <Text style={styles.heroGreeting}>Bonjour, agent.</Text>
        <Text style={styles.heroTitle}>Un contrôle clair, en quelques secondes.</Text>
        <Text style={styles.heroCopy}>Scannez le véhicule puis le badge chauffeur pour obtenir une décision exploitable sur le terrain.</Text>
        <Pressable
          style={({ pressed }) => [styles.primaryButton, pressed && styles.pressed]}
          onPress={onStart}
          accessibilityRole="button"
        >
          <View style={styles.primaryButtonIcon}><Ionicons name="scan-outline" size={20} color={isDark ? '#092B22' : '#FFFFFF'} /></View>
          <Text style={styles.primaryButtonText}>Démarrer un contrôle</Text>
          <Ionicons name="arrow-forward" size={19} color={isDark ? '#092B22' : '#FFFFFF'} />
        </Pressable>
        <View style={styles.heroFootline}>
          <Text style={styles.heroFootlineLabel}>VERIFICATION QR</Text>
          <Text style={styles.heroFootlineValue}>Serveur + cache local</Text>
        </View>
      </View>

      <View style={styles.sectionHeader}>
        <Text style={styles.sectionTitle}>Vue d’ensemble</Text>
        <Text style={styles.sectionAction}>EN DIRECT</Text>
      </View>
      <View style={styles.statusCard}>
        <StatusRow label="Habilitation" value={isControlAgent ? 'Agent de contrôle' : 'Non reconnue'} />
        <View style={styles.divider} />
        <StatusRow label="Synchronisation" value={pendingCount ? `${pendingCount} élément(s) en attente` : 'Tout est à jour'} valueColor={pendingCount ? colors.warningText : colors.success} />
        <View style={styles.divider} />
        <StatusRow label="Registre local" value={syncSnapshotAt ? `Mis à jour ${formatControlDate(syncSnapshotAt)}` : 'Pas encore synchronisé'} />
      </View>

      <Pressable
        style={({ pressed }) => [styles.queueCallout, pressed && styles.calloutPressed]}
        onPress={onOpenQueue}
        accessibilityRole="button"
        accessibilityLabel={pendingCount ? `File d'envoi, ${pendingCount} élément(s) en attente` : 'File d’envoi, aucun élément en attente'}
      >
        <View style={styles.queueIcon}><AppIcon name="cloud-upload-outline" size={21} tone="inverse" /></View>
        <View style={styles.queueCopy}>
          <Text style={styles.queueTitle}>File terrain</Text>
          <Text style={styles.queueSubtitle}>{pendingCount ? `${pendingCount} élément${pendingCount > 1 ? 's' : ''} en attente` : 'Aucun élément en attente'}</Text>
        </View>
        <AppIcon name="chevron-forward" size={19} tone="secondary" />
      </Pressable>
      <DemoNotice text="Les contrôles et signalements restent chiffrés sur l’appareil jusqu’à confirmation du serveur." />
    </>
  );
}

const trafficLevelOptions: Array<{ value: TrafficLevel; label: string; detail: string }> = [
  { value: 'FLUID', label: 'Fluide', detail: 'Circulation légère' },
  { value: 'NORMAL', label: 'Normal', detail: 'Circulation habituelle' },
  { value: 'DENSE', label: 'Dense', detail: 'Circulation ralentie' },
  { value: 'BLOCKED', label: 'Bloqué', detail: 'Circulation presque à l’arrêt' },
];

function TrafficScreen({ counts, onSubmit, onRefresh, onBack }: { counts: TrafficCount[]; onSubmit: (level: TrafficLevel, note: string) => Promise<void>; onRefresh: () => Promise<void>; onBack: () => void }) {
  const [level, setLevel] = useState<TrafficLevel | null>(null);
  const [note, setNote] = useState('');
  return <>
    <BackButton label="Retour" onPress={onBack} />
    <Text style={styles.pageEyebrow}>Mobilité</Text>
    <Text style={styles.pageTitle}>État du trafic</Text>
    <Text style={styles.pageSubtitle}>Choisissez le niveau observé. La position est ajoutée automatiquement.</Text>
    <Text style={styles.sectionTitle}>Comment circule-t-on ?</Text>
    <View style={styles.trafficLevelGrid}>
      {trafficLevelOptions.map((option) => {
        const selected = level === option.value;
        return <Pressable key={option.value} style={({ pressed }) => [styles.trafficLevelOption, selected && styles.trafficLevelSelected, pressed && styles.rowPressed]} onPress={() => setLevel(option.value)} accessibilityRole="radio" accessibilityState={{ selected }}>
          <Text style={[styles.trafficLevelLabel, selected && styles.trafficLevelLabelSelected]}>{option.label}</Text>
          <Text style={styles.trafficLevelDetail}>{option.detail}</Text>
        </Pressable>;
      })}
    </View>
    <Text style={[styles.sectionTitle, styles.spacedSection]}>Précision <Text style={styles.optionalText}>· facultative</Text></Text>
    <TextInput style={[styles.noteInput, styles.trafficNoteInput]} value={note} onChangeText={setNote} maxLength={280} multiline placeholder="Ex. travaux, marché, accident…" placeholderTextColor="#89948E" accessibilityLabel="Précision facultative sur le trafic" />
    <Pressable style={({ pressed }) => [styles.primaryButton, !level && styles.disabledButton, pressed && styles.pressed]} onPress={() => level && void onSubmit(level, note)} disabled={!level} accessibilityRole="button">
      <Text style={styles.primaryButtonText}>Enregistrer l’observation</Text>
    </Pressable>
    <View style={styles.trafficHistoryHeader}>
      <Text style={styles.sectionTitle}>Dernières observations</Text>
      <Pressable onPress={() => void onRefresh()} accessibilityRole="button"><Text style={styles.backText}>Actualiser</Text></Pressable>
    </View>
    {counts.map((count) => {
      const observedLevel = trafficLevelOptions.find((option) => option.value === count.traffic_level);
      return <View key={count.id} style={styles.queueItem}>
        <Text style={styles.queueItemTitle}>{observedLevel?.label ?? `${count.tuk_count} tuk-tuk · ${count.cyclo_count} cyclo`}</Text>
        <Text style={styles.queueItemMeta}>{formatControlDate(count.started_at)}{count.zone ? ` · ${count.zone}` : ''}{count.note ? ` · ${count.note}` : ''}</Text>
      </View>;
    })}
    {counts.length === 0 ? <View style={styles.emptyCard}><AppIcon name="speedometer-outline" size={28} tone="secondary" /><Text style={styles.emptyTitle}>Aucune observation</Text><Text style={styles.emptyCopy}>Choisissez un niveau pour enregistrer le premier relevé de trafic.</Text></View> : null}
  </>;
}

function NotificationsScreen({ items, unreadCount, onRead, onReadAll, onRefresh, onBack }: { items: NotificationItem[]; unreadCount: number; onRead: (id: string) => Promise<void>; onReadAll: () => Promise<void>; onRefresh: () => Promise<void>; onBack: () => void }) {
  return <>
    <BackButton label="Retour" onPress={onBack} />
    <Text style={styles.pageEyebrow}>Notifications</Text><Text style={styles.pageTitle}>Alertes</Text>
    <Text style={styles.pageSubtitle}>{unreadCount} notification{unreadCount > 1 ? 's' : ''} non lue{unreadCount > 1 ? 's' : ''}</Text>
    <View style={{ flexDirection: 'row', gap: spacing.sm }}><Pressable style={[styles.secondaryButton, { flex: 1 }]} onPress={() => void onReadAll()}><Text style={styles.secondaryButtonText}>Tout lire</Text></Pressable><Pressable style={[styles.secondaryButton, { flex: 1 }]} onPress={() => void onRefresh()}><Text style={styles.secondaryButtonText}>Actualiser</Text></Pressable></View>
    {items.map((item) => <Pressable key={item.id} style={[styles.queueItem, item.read_at ? undefined : styles.optionRowActive]} onPress={() => item.read_at ? undefined : void onRead(item.id)}><Text style={styles.queueItemTitle}>{item.message}</Text><Text style={styles.queueItemMeta}>{item.type} · {item.read_at ? 'Lue' : 'Non lue'}</Text></Pressable>)}
    {items.length === 0 ? <View style={styles.emptyCard}><AppIcon name="notifications-off-outline" size={28} tone="secondary" /><Text style={styles.emptyTitle}>Aucune alerte</Text><Text style={styles.emptyCopy}>Les notifications importantes du registre apparaîtront ici.</Text></View> : null}
  </>;
}

function InspectionHistoryScreen({ items, onRefresh, onBack }: { items: Inspection[]; onRefresh: () => Promise<void>; onBack: () => void }) {
  return <>
    <BackButton label="Retour" onPress={onBack} />
    <Text style={styles.pageEyebrow}>Contrôles</Text><Text style={styles.pageTitle}>Historique serveur</Text>
    <Pressable style={styles.secondaryButton} onPress={() => void onRefresh()}><Text style={styles.secondaryButtonText}>Actualiser</Text></Pressable>
    {items.map((item) => <View key={item.id} style={styles.queueItem}><Text style={styles.queueItemTitle}>{item.result}</Text><Text style={styles.queueItemMeta}>{formatControlDate(item.inspected_at)} · {item.reason_codes.join(', ') || 'Aucune anomalie'}</Text></View>)}
    {items.length === 0 ? <View style={styles.emptyCard}><Text style={styles.emptyTitle}>Aucun contrôle</Text><Text style={styles.emptyCopy}>Les contrôles du serveur apparaîtront ici.</Text></View> : null}
  </>;
}

function VehicleScanConfirmationScreen({ onContinue, onRescan }: { onContinue: () => void; onRescan: () => void }) {
  const isDark = useColorScheme() === 'dark';
  return (
    <>
      <BackButton label="Rescanner le véhicule" onPress={onRescan} />
      <Text style={styles.pageTitle}>QR véhicule lu</Text>
      <View style={styles.vehicleScanFeedback}>
        <Ionicons name="checkmark-circle" size={22} color={isDark ? '#6DD09C' : '#1D8058'} />
        <Text style={styles.vehicleScanTitle}>Le code correspond à un QR véhicule.</Text>
      </View>
      <Text style={styles.pageSubtitle}>La vérification complète sera faite après le scan du badge chauffeur. Présentez maintenant son QR.</Text>
      <Pressable style={({ pressed }) => [styles.primaryButton, pressed && styles.pressed]} onPress={onContinue} accessibilityRole="button">
        <Text style={styles.primaryButtonText}>Continuer vers le chauffeur</Text>
        <Ionicons name="arrow-forward" size={19} color={isDark ? '#2F2106' : '#4B3306'} />
      </Pressable>
    </>
  );
}

function ScanScreen({
  kind,
  scannedItem,
  onSubmitToken,
  onBack,
}: {
  kind: 'vehicle' | 'driver';
  scannedItem?: string;
  onSubmitToken: (token: string) => Promise<void>;
  onBack: () => void;
}) {
  const isVehicle = kind === 'vehicle';
  const [permission, requestPermission] = useCameraPermissions();
  const [scanLocked, setScanLocked] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [token, setToken] = useState('');
  const [manualEntryVisible, setManualEntryVisible] = useState(false);
  const scanLockedRef = useRef(false);

  async function handleBarcode(data: string) {
    if (scanLockedRef.current) return;
    scanLockedRef.current = true;
    setScanLocked(true);
    setCameraError(null);
    setToken(data);
    try {
      await onSubmitToken(data);
    } finally {
      scanLockedRef.current = false;
      setScanLocked(false);
    }
  }

  return (
    <>
      <BackButton label="Retour" onPress={onBack} />
      <View style={styles.stepProgress} accessibilityLabel={`Étape ${isVehicle ? '1' : '2'} sur 2`}>
        <View style={styles.stepIndicator}>
          <Text style={styles.stepNumber}>1</Text>
          <Text style={[styles.stepLabel, isVehicle && styles.stepLabelActive]}>Véhicule</Text>
        </View>
        <View style={[styles.stepConnector, !isVehicle && styles.stepConnectorActive]} />
        <View style={styles.stepIndicator}>
          <Text style={[styles.stepNumber, !isVehicle && styles.stepNumberActive]}>2</Text>
          <Text style={[styles.stepLabel, !isVehicle && styles.stepLabelActive]}>Chauffeur</Text>
        </View>
      </View>
      <Text style={styles.pageEyebrow}>Étape {isVehicle ? '1' : '2'} sur 2</Text>
      <Text style={styles.pageTitle}>{isVehicle ? 'Scanner le véhicule' : 'Scanner le conducteur'}</Text>
      <Text style={styles.pageSubtitle}>
        {isVehicle ? 'Scannez le QR du titre du véhicule.' : 'Scannez maintenant la carte du conducteur.'}
      </Text>
      {scannedItem ? <View style={styles.scannedStrip}><Text style={styles.scannedCheck}>✓</Text><Text style={styles.scannedText}>{scannedItem}</Text></View> : null}
      <View style={[styles.scanUnavailable, { padding: 0, overflow: 'hidden' }]}>
        {permission?.granted ? (
          <CameraView
            style={{ width: '100%', height: 300 }}
            facing="back"
            barcodeScannerSettings={{ barcodeTypes: ['qr'] }}
            onBarcodeScanned={scanLocked ? undefined : ({ data }) => void handleBarcode(data)}
            onMountError={(event) => setCameraError(event.message)}
          />
        ) : (
          <View style={{ minHeight: 180, justifyContent: 'center', alignItems: 'center', padding: spacing.lg }}>
            <Text style={styles.scanUnavailableTitle}>Caméra requise</Text>
            <Text style={styles.scanUnavailableCopy}>
              {permission?.canAskAgain === false
                ? 'Autorisez l’accès à la caméra dans les réglages de votre appareil.'
                : 'Autorisez la caméra pour scanner le QR officiel.'}
            </Text>
            {permission?.canAskAgain !== false ? (
              <Pressable
                style={[styles.primaryButton, { marginTop: spacing.md }]}
                onPress={() => void requestPermission()}
                accessibilityRole="button"
              >
                <Text style={styles.primaryButtonText}>Autoriser la caméra</Text>
              </Pressable>
            ) : null}
          </View>
        )}
      </View>
      {cameraError ? <Text style={styles.inlineWarningText}>{`Caméra indisponible : ${cameraError}`}</Text> : null}
      {scanLocked ? <Text style={styles.pageSubtitle}>QR détecté, vérification en cours…</Text> : null}
      <Pressable
        style={styles.manualEntryToggle}
        onPress={() => setManualEntryVisible((visible) => !visible)}
        accessibilityRole="button"
        accessibilityState={{ expanded: manualEntryVisible }}
      >
        <AppIcon name="key-outline" size={18} />
        <Text style={styles.manualEntryToggleText}>
          {manualEntryVisible ? 'Masquer la saisie manuelle' : 'La caméra ne fonctionne pas ?'}
        </Text>
      </Pressable>
      {manualEntryVisible ? (
        <View style={styles.scanUnavailable}>
          <Text style={styles.scanUnavailableTitle}>Saisie manuelle du code</Text>
          <TextInput
            style={[styles.noteInput, { minHeight: 72, marginTop: spacing.sm }]}
            value={token}
            onChangeText={setToken}
            placeholder="QR token"
            placeholderTextColor="#89948E"
            autoCapitalize="none"
            autoCorrect={false}
            multiline
            accessibilityLabel="Jeton QR"
          />
          <Pressable
            style={({ pressed }) => [styles.primaryButton, pressed && styles.pressed]}
            onPress={() => void onSubmitToken(token)}
            accessibilityRole="button"
          >
            <Text style={styles.primaryButtonText}>Vérifier le code</Text>
          </Pressable>
        </View>
      ) : null}
      <DemoNotice text="QR vérifié par le serveur ou par le dernier registre synchronisé si le réseau est indisponible." />
    </>
  );
}

function NewControlScreen({
  infractions,
  note,
  onToggle,
  onNoteChange,
  onSave,
  onBack,
}: {
  infractions: InfractionCode[];
  note: string;
  onToggle: (code: InfractionCode) => void;
  onNoteChange: (value: string) => void;
  onSave: () => void;
  onBack: () => void;
}) {
  return (
    <>
      <BackButton label="Résultat précédent" onPress={onBack} />
      <Text style={styles.pageEyebrow}>Nouveau contrôle · hors ligne</Text>
      <Text style={styles.pageTitle}>Saisir le constat</Text>
      <Text style={styles.pageSubtitle}>Le contrôle est enregistré sur cet appareil et envoyé dès que le réseau est disponible.</Text>
      <Text style={styles.sectionTitle}>Infractions constatées</Text>
      {infractionOptions.map((option) => {
        const active = infractions.includes(option.code);
        return (
          <Pressable
            key={option.code}
            style={({ pressed }) => [styles.optionRow, active && styles.optionRowActive, pressed && styles.rowPressed]}
            onPress={() => onToggle(option.code)}
            accessibilityRole="checkbox"
            accessibilityState={{ checked: active }}
          >
            <View style={[styles.checkbox, active && styles.checkboxActive]}>{active ? <Text style={styles.checkboxTick}>✓</Text> : null}</View>
            <View style={styles.optionCopy}><Text style={styles.optionTitle}>{option.label}</Text><Text style={styles.optionDetail}>{option.detail}</Text></View>
          </Pressable>
        );
      })}
      <Text style={[styles.sectionTitle, styles.spacedSection]}>Note de terrain <Text style={styles.optionalText}>· facultative</Text></Text>
      <TextInput
        style={styles.noteInput}
        value={note}
        onChangeText={onNoteChange}
        placeholder="Ajoutez un détail utile au suivi…"
        placeholderTextColor="#89948E"
        multiline
        maxLength={280}
        textAlignVertical="top"
        accessibilityLabel="Note de terrain facultative"
      />
      <Text style={styles.inputCounter}>{note.length}/280</Text>
      <Pressable style={({ pressed }) => [styles.primaryButton, pressed && styles.pressed]} onPress={onSave} accessibilityRole="button">
        <Text style={styles.primaryButtonText}>Enregistrer hors ligne</Text>
      </Pressable>
    </>
  );
}

const reportReasonOptions: Array<{ code: ReportReasonCode; label: string }> = [
  { code: 'DOCUMENT', label: 'Document' },
  { code: 'IDENTITY', label: 'Identité' },
  { code: 'ASSOCIATION', label: 'Association véhicule / chauffeur' },
  { code: 'QR', label: 'QR code' },
  { code: 'FALSIFICATION', label: 'Falsification' },
  { code: 'DUPLICATE', label: 'Doublon' },
  { code: 'OTHER', label: 'Autre' },
];

function AuthorityReportScreen({
  targetType,
  onTargetType,
  vehicleLabel,
  driverLabel,
  fraudAnalysis,
  reason,
  onReason,
  description,
  onDescription,
  evidence,
  onPickEvidence,
  onRemoveEvidence,
  onSubmit,
  onBack,
  busy,
}: {
  targetType: ReportTargetType;
  onTargetType: (value: ReportTargetType) => void;
  vehicleLabel: string;
  driverLabel: string;
  fraudAnalysis?: FraudAnalysis;
  reason: ReportReasonCode;
  onReason: (value: ReportReasonCode) => void;
  description: string;
  onDescription: (value: string) => void;
  evidence: QueuedReport['evidence'];
  onPickEvidence: () => void;
  onRemoveEvidence: (uri: string) => void;
  onSubmit: () => void;
  onBack: () => void;
  busy: boolean;
}) {
  return <>
    <BackButton label="Résultat précédent" onPress={onBack} />
    <Text style={styles.pageEyebrow}>Signalement · sécurisé et hors ligne</Text>
    <Text style={styles.pageTitle}>Décrire un fait observé</Text>
    <Text style={styles.pageSubtitle}>Le signalement sera transmis à la mairie. Il ne suspend ni ne sanctionne automatiquement la personne visée.</Text>
    {fraudAnalysis ? (
      <View style={[styles.queueItem, { gap: spacing.xs }]}>
        <Text style={styles.queueItemTitle}>
          Analyse MobiFraud · {fraudAnalysis.status === 'SUCCEEDED' ? 'jointe' : 'à compléter'}
        </Text>
        <Text style={styles.queueItemMeta}>
          Priorité indicative : {fraudAnalysis.severity}
        </Text>
        <Text style={styles.queueItemMeta}>
          {fraudAnalysis.status === 'SUCCEEDED'
            ? 'La mairie recevra les indices et les recommandations.'
            : 'Le serveur tentera l’analyse après synchronisation.'}
        </Text>
        <Text style={styles.queueItemMeta}>
          Une alerte constitue une piste à vérifier, pas une conclusion de fraude.
        </Text>
      </View>
    ) : null}
    <Text style={styles.sectionTitle}>Cible du signalement</Text>
    {(['VEHICLE', 'DRIVER'] as const).map((type) => {
      const selected = targetType === type;
      return <Pressable key={type} onPress={() => onTargetType(type)} style={[styles.optionRow, selected && styles.optionRowActive]} accessibilityRole="radio" accessibilityState={{ selected }}>
        <View style={[styles.checkbox, selected && styles.checkboxActive]}>{selected ? <Text style={styles.checkboxTick}>✓</Text> : null}</View>
        <View style={styles.optionCopy}><Text style={styles.optionTitle}>{type === 'VEHICLE' ? 'Véhicule' : 'Chauffeur'}</Text><Text style={styles.optionDetail}>{type === 'VEHICLE' ? vehicleLabel : driverLabel}</Text></View>
      </Pressable>;
    })}
    <Text style={[styles.sectionTitle, styles.spacedSection]}>Motif</Text>
    <View style={{ gap: spacing.xs }}>
      {reportReasonOptions.map((option) => <Pressable key={option.code} onPress={() => onReason(option.code)} style={[styles.secondaryButton, { alignItems: 'flex-start' }, reason === option.code && styles.optionRowActive]} accessibilityRole="radio" accessibilityState={{ selected: reason === option.code }}><Text style={styles.secondaryButtonText}>{option.label}</Text></Pressable>)}
    </View>
    <Text style={[styles.sectionTitle, styles.spacedSection]}>Description des faits</Text>
    <TextInput style={[styles.noteInput, { minHeight: 120, textAlignVertical: 'top' }]} value={description} onChangeText={onDescription} maxLength={2000} multiline placeholder="Décrivez ce que vous avez constaté, sans supposition." accessibilityLabel="Description du signalement" />
    <Text style={styles.inputCounter}>{description.length}/2000</Text>
    <Text style={[styles.sectionTitle, styles.spacedSection]}>Preuves privées · 3 fichiers maximum</Text>
    <Pressable style={styles.secondaryButton} onPress={onPickEvidence} disabled={busy || evidence.length >= 3} accessibilityRole="button"><Text style={styles.secondaryButtonText}>Ajouter des photos ({evidence.length}/3)</Text></Pressable>
    {evidence.map((file) => <View key={file.uri} style={[styles.queueItem, { flexDirection: 'row', alignItems: 'center', gap: spacing.md }]}>
      <Image source={{ uri: file.uri }} style={{ width: 64, height: 64, borderRadius: radius.control }} accessibilityLabel="Aperçu de la preuve" />
      <Text style={[styles.queueItemMeta, { flex: 1 }]} numberOfLines={1}>{file.name}</Text>
      <Pressable onPress={() => onRemoveEvidence(file.uri)} accessibilityRole="button" accessibilityLabel="Retirer la preuve"><Text style={{ color: colors.error, padding: spacing.sm }}>Retirer</Text></Pressable>
    </View>)}
    <Text style={[styles.pageSubtitle, { marginTop: spacing.md }]}>La position GPS sera jointe au signalement. Le brouillon et les photos restent sur cet appareil jusqu’à leur synchronisation.</Text>
    <Pressable style={[styles.primaryButton, { marginTop: spacing.md }, busy && { opacity: 0.6 }]} onPress={onSubmit} disabled={busy} accessibilityRole="button"><Text style={styles.primaryButtonText}>{busy ? 'Enregistrement…' : 'Enregistrer le signalement'}</Text></Pressable>
  </>;
}

function QueueScreen({
  queue,
  reports,
  onOpen,
  onSync,
  onSyncReport,
  onStart,
}: {
  queue: QueuedControl[];
  reports: QueuedReport[];
  onOpen: (control: QueuedControl) => void;
  onSync: (id: string) => void;
  onSyncReport: (report: QueuedReport) => void;
  onStart: () => void;
}) {
  const pending = queue.filter((item) => item.syncState === 'pending').length + reports.filter((item) => item.syncState === 'pending' || item.evidenceSyncState === 'pending').length;
  return (
    <>
      <Text style={styles.pageEyebrow}>File d’envoi</Text>
      <Text style={styles.pageTitle}>File terrain</Text>
      <Text style={styles.pageSubtitle}>Les contrôles, signalements et preuves restent sur cet appareil et repartent à la reconnexion.</Text>
      <View style={styles.queueSummary}>
        <View><Text style={styles.summaryNumber}>{pending}</Text><Text style={styles.summaryLabel}>À envoyer</Text></View>
        <View style={styles.summarySeparator} />
        <View><Text style={styles.summaryNumber}>{queue.filter((item) => item.syncState === 'accepted').length + reports.filter((item) => item.syncState === 'accepted' && item.evidenceSyncState === 'accepted').length}</Text><Text style={styles.summaryLabel}>Confirmés serveur</Text></View>
      </View>
      {queue.length === 0 && reports.length === 0 ? (
        <View style={styles.emptyCard}>
          <Text style={styles.emptyTitle}>La file est vide</Text>
          <Text style={styles.emptyCopy}>Les prochains contrôles hors ligne apparaîtront ici.</Text>
          <Pressable style={({ pressed }) => [styles.secondaryButton, pressed && styles.pressed]} onPress={onStart} accessibilityRole="button"><Text style={styles.secondaryButtonText}>Démarrer un contrôle</Text></Pressable>
        </View>
      ) : (
        queue.map((control) => (
          <View key={control.id} style={styles.queueItem}>
            <Pressable onPress={() => onOpen(control)} style={({ pressed }) => [styles.queueItemMain, pressed && styles.rowPressed]} accessibilityRole="button">
              <View style={styles.queueItemCopy}>
                <Text style={styles.queueItemTitle}>{control.vehicle.code}</Text>
                <Text style={styles.queueItemMeta}>{control.driver.displayName} · {formatControlDate(control.createdAt)}</Text>
                <QueueState state={control.syncState} />
              </View>
              <AppIcon name="chevron-forward" size={18} tone="secondary" />
            </Pressable>
            {control.syncState === 'pending' ? (
              <Pressable style={({ pressed }) => [styles.simulateLink, pressed && styles.rowPressed]} onPress={() => onSync(control.id)} accessibilityRole="button">
                <Text style={styles.simulateLinkText}>Envoyer le contrôle</Text>
              </Pressable>
            ) : null}
          </View>
        ))
      )}
      {reports.length > 0 ? <>
        <Text style={[styles.sectionTitle, styles.spacedSection]}>Signalements</Text>
        {reports.map((report) => <View key={report.client_id} style={styles.queueItem}>
          <Text style={styles.queueItemTitle}>{report.target_type === 'VEHICLE' ? 'Véhicule' : 'Chauffeur'} · {report.reason_code}</Text>
          <Text style={styles.queueItemMeta}>{formatControlDate(report.createdAt)} · {report.evidence.length} preuve(s) locale(s)</Text>
          <Text style={styles.queueItemMeta}>{report.syncError ?? (report.syncState === 'accepted' && report.evidenceSyncState === 'accepted' ? 'Confirmé par la mairie' : report.report_id ? 'Signalement reçu; envoi des preuves en attente' : 'En attente de synchronisation')}</Text>
          {report.syncState === 'pending' || report.evidenceSyncState === 'pending' ? <Pressable style={({ pressed }) => [styles.simulateLink, pressed && styles.rowPressed]} onPress={() => onSyncReport(report)} accessibilityRole="button"><Text style={styles.simulateLinkText}>Renvoyer le signalement</Text></Pressable> : null}
        </View>)}
      </> : null}
    </>
  );
}

function ControlDetailScreen({ control, onBack, onAcknowledge }: { control: QueuedControl; onBack: () => void; onAcknowledge: () => void }) {
  return (
    <>
      <BackButton label="File de synchronisation" onPress={onBack} />
      <Text style={styles.pageTitle}>Détail du contrôle</Text>
      <View style={styles.identityPanel}>
        <Text style={styles.detailFieldLabel}>Identifiant du contrôle</Text>
        <Text style={styles.identityCode} selectable>{control.vehicle.code}</Text>
        <Text style={styles.identityMeta}>Créé le {formatControlDate(control.createdAt)}</Text>
        <View style={styles.divider} />
        <Text style={styles.detailFieldLabel}>Identifiant local</Text>
        <Text style={styles.localId} selectable>{control.id}</Text>
      </View>

      <View style={styles.detailStateCard}>
        <QueueState state={control.syncState} />
        <Text style={styles.detailStateNote}>
          {control.syncState === 'accepted'
            ? 'Le serveur a accepté ce contrôle.'
            : control.syncError ?? 'En attente locale. Utilisez Envoyer pour synchroniser ce contrôle.'}
        </Text>
      </View>

      <Text style={styles.sectionTitle}>Véhicule</Text>
      <View style={styles.dataPanel}>
        <DetailField label="Immatriculation" value={control.vehicle.plate} prominent />
        <View style={styles.divider} />
        <DetailField label="Type" value={control.vehicle.type} />
        <View style={styles.divider} />
        <DetailField label="Couleur" value={control.vehicle.color} />
        <View style={styles.divider} />
        <DetailField label="Zone déclarée" value={control.vehicle.zone} />
      </View>

      <Text style={[styles.sectionTitle, styles.spacedSection]}>Conducteur</Text>
      <View style={styles.dataPanel}>
        <DetailField label="Nom" value={control.driver.displayName} prominent />
        <View style={styles.divider} />
        <DetailField label="Carte" value={control.driver.cardNumber} />
        <View style={styles.divider} />
        <DetailField label="Certificat déclaré" value={control.driver.certificate} />
      </View>
      <Text style={styles.detailStateNote}>La vérification du QR utilise le dernier snapshot du registre disponible sur cet appareil.</Text>

      <Text style={[styles.sectionTitle, styles.spacedSection]}>Constat</Text>
      {control.infractions.length ? (
        <View style={styles.dataPanel}>
          {control.infractions.map((code, index) => {
            const option = infractionOptions.find((item) => item.code === code);
            return (
              <View key={code}>
                {index > 0 ? <View style={styles.divider} /> : null}
                <DetailField label="Infraction" value={option?.label ?? 'Infraction'} />
              </View>
            );
          })}
        </View>
      ) : (
        <View style={styles.emptyInfraction}>
          <Text style={styles.emptyInfractionTitle}>Aucune infraction sélectionnée</Text>
          <Text style={styles.emptyInfractionCopy}>Le contrôle a été enregistré sans constat.</Text>
        </View>
      )}
      {control.note ? <View style={styles.notePreview}><Text style={styles.notePreviewLabel}>Note de terrain</Text><Text style={styles.notePreviewText}>{control.note}</Text></View> : null}
      {control.syncState === 'pending' ? (
        <Pressable style={({ pressed }) => [styles.secondaryButton, pressed && styles.pressed]} onPress={onAcknowledge} accessibilityRole="button"><Text style={styles.secondaryButtonText}>Envoyer au serveur</Text></Pressable>
      ) : null}
    </>
  );
}

function DetailField({ label, value, prominent = false }: { label: string; value: string; prominent?: boolean }) {
  return (
    <View style={styles.detailField}>
      <Text style={styles.detailFieldLabel}>{label}</Text>
      <Text style={[styles.detailFieldValue, prominent && styles.detailFieldValueProminent]}>{value}</Text>
    </View>
  );
}

function StatusRow({ label, value, valueColor = colors.textPrimary }: { label: string; value: string; valueColor?: ColorValue }) {
  return <View style={styles.statusRow}><Text style={styles.statusLabel}>{label}</Text><View style={styles.statusValueWrap}><Text style={[styles.statusValue, { color: valueColor }]}>{value}</Text></View></View>;
}

function QueueState({ state }: { state: QueuedControl['syncState'] }) {
  const accepted = state === 'accepted';
  return (
    <View style={[styles.queueState, accepted ? styles.queueStateAccepted : styles.queueStatePending]}>
      <Text style={[styles.queueStateText, accepted ? styles.queueStateTextAccepted : styles.queueStateTextPending]}>
        {state === 'accepted' ? 'Acquitté par le serveur' : 'En attente locale'}
      </Text>
    </View>
  );
}

function NavButton({
  icon,
  activeIcon,
  label,
  badge,
  active,
  onPress,
}: {
  icon: keyof typeof Ionicons.glyphMap;
  activeIcon: keyof typeof Ionicons.glyphMap;
  label: string;
  badge?: number;
  active: boolean;
  onPress: () => void;
}) {
  return (
    <Pressable
      style={({ pressed }) => [styles.navButton, pressed && styles.navPressed]}
      onPress={onPress}
      accessibilityRole="tab"
      accessibilityState={{ selected: active }}
      accessibilityLabel={badge ? `${label}, ${badge} contrôle${badge > 1 ? 's' : ''} en attente` : label}
    >
      <View style={styles.navIndicatorWrap}>
        {active ? <View style={styles.navIndicator} /> : null}
      </View>
      <View style={styles.navContent}>
        <AppIcon name={active ? activeIcon : icon} size={20} tone={active ? 'primary' : 'secondary'} />
        <Text style={[styles.navLabel, active && styles.navActive]}>{label}</Text>
        {badge ? <Text style={styles.navBadge}>{badge}</Text> : null}
      </View>
    </Pressable>
  );
}

function BackButton({ label, onPress }: { label: string; onPress: () => void }) {
  return (
    <Pressable style={({ pressed }) => [styles.backButton, pressed && styles.navPressed]} onPress={onPress} accessibilityRole="button" hitSlop={6}>
      <AppIcon name="chevron-back" size={20} />
      <Text style={styles.backText}>{label}</Text>
    </Pressable>
  );
}

function DemoNotice({ text }: { text: string }) {
  return <Text style={styles.demoNotice}>{text}</Text>;
}

function AppIcon({
  name,
  size = 20,
  tone = 'primary',
}: {
  name: keyof typeof Ionicons.glyphMap;
  size?: number;
  tone?: 'primary' | 'secondary' | 'inverse';
}) {
  const isDark = useColorScheme() === 'dark';
  const color = tone === 'inverse'
    ? (isDark ? '#092B22' : '#FFFFFF')
    : tone === 'secondary'
      ? (isDark ? '#AAB9B1' : '#63736A')
      : (isDark ? '#84D8B7' : '#0F5B4D');
  return <Ionicons name={name} size={size} color={color} />;
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: colors.background },
  appShell: { flex: 1, backgroundColor: colors.background },
  topBar: { width: '100%', maxWidth: 680, minHeight: 76, alignSelf: 'center', flexDirection: 'row', alignItems: 'center', paddingHorizontal: spacing.xl, paddingVertical: spacing.md, gap: spacing.md, backgroundColor: colors.surface, borderBottomWidth: StyleSheet.hairlineWidth, borderBottomColor: colors.border },
  topBarLogoFrame: { width: 44, height: 44, borderRadius: 15, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.accent, transform: [{ rotate: '-4deg' }] },
  topBarLogo: { width: 36, height: 36, borderRadius: 12, transform: [{ rotate: '4deg' }] },
  topBarTitleWrap: { flex: 1, gap: 3 },
  topBarTitle: { color: colors.textPrimary, fontSize: 18, fontWeight: '800', letterSpacing: -0.2 },
  topBarSubtitle: { color: colors.textSecondary, fontSize: typeScale.caption, fontWeight: '600', letterSpacing: 0.2 },
  settingsButton: { width: 44, height: 44, borderRadius: 15, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.background, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  sessionLoading: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  rideOverlay: { position: 'absolute', top: 0, right: 0, bottom: 0, left: 0, zIndex: 20, alignItems: 'center', justifyContent: 'center', paddingHorizontal: spacing.xl, backgroundColor: 'rgba(11, 31, 24, 0.28)' },
  rideCard: { width: '100%', maxWidth: 360, minHeight: 92, justifyContent: 'center', paddingHorizontal: spacing.md, paddingVertical: spacing.sm, borderRadius: radius.panel, backgroundColor: colors.surfaceRaised, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border, shadowColor: '#0D2119', shadowOpacity: 0.16, shadowRadius: 20, shadowOffset: { width: 0, height: 10 }, elevation: 8 },
  content: { width: '100%', maxWidth: 680, alignSelf: 'center', paddingHorizontal: spacing.xl, paddingTop: spacing.xl, paddingBottom: spacing.xxl, gap: spacing.lg },
  heroCard: { gap: spacing.sm, padding: spacing.xl, borderRadius: radius.panel, backgroundColor: colors.primary, overflow: 'hidden', shadowColor: '#0B392E', shadowOpacity: 0.18, shadowRadius: 18, shadowOffset: { width: 0, height: 10 }, elevation: 5 },
  heroTopline: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.sm },
  heroKicker: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm },
  heroKickerIcon: { width: 28, height: 28, borderRadius: 10, alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(255,255,255,0.16)' },
  heroKickerText: { color: colors.onPrimary, fontSize: 11, fontWeight: '800', letterSpacing: 1.1 },
  livePill: { flexDirection: 'row', alignItems: 'center', gap: spacing.xs, paddingHorizontal: spacing.sm, paddingVertical: 6, borderRadius: radius.round, backgroundColor: 'rgba(255,255,255,0.14)' },
  livePillText: { color: colors.onPrimary, fontSize: 10, fontWeight: '800', letterSpacing: 0.9 },
  heroGreeting: { color: colors.onPrimary, fontSize: typeScale.footnote, fontWeight: '600', opacity: 0.78, marginTop: spacing.md },
  heroTitle: { color: colors.onPrimary, fontSize: 30, lineHeight: 35, fontWeight: '800', letterSpacing: -0.7, maxWidth: 310 },
  heroCopy: { color: colors.onPrimary, opacity: 0.78, fontSize: typeScale.body, lineHeight: 22, marginTop: spacing.xs, maxWidth: 360 },
  heroFootline: { flexDirection: 'row', justifyContent: 'space-between', gap: spacing.md, marginTop: spacing.md, paddingTop: spacing.md, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: 'rgba(255,255,255,0.22)' },
  heroFootlineLabel: { color: colors.onPrimary, opacity: 0.68, fontSize: 10, fontWeight: '800', letterSpacing: 0.8 },
  heroFootlineValue: { color: colors.onPrimary, opacity: 0.85, fontSize: typeScale.caption, fontWeight: '600' },
  primaryButton: { minHeight: 58, borderRadius: 16, backgroundColor: colors.accent, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: spacing.sm, paddingHorizontal: spacing.lg, marginTop: spacing.lg, shadowColor: '#301F02', shadowOpacity: 0.16, shadowRadius: 8, shadowOffset: { width: 0, height: 4 }, elevation: 3 },
  primaryButtonIcon: { width: 34, height: 34, borderRadius: 11, alignItems: 'center', justifyContent: 'center', backgroundColor: 'rgba(255,255,255,0.18)' },
  primaryButtonText: { color: colors.accentInk, fontSize: typeScale.body, fontWeight: '800', letterSpacing: -0.1 },
  disabledButton: { opacity: 0.45 },
  pressed: { opacity: 0.82, transform: [{ scale: 0.985 }] },
  iconPressed: { opacity: 0.72, transform: [{ scale: 0.94 }] },
  rowPressed: { backgroundColor: colors.primaryLight, transform: [{ scale: 0.995 }] },
  navPressed: { opacity: 0.72, transform: [{ scale: 0.96 }] },
  calloutPressed: { backgroundColor: colors.primaryLight, transform: [{ scale: 0.99 }] },
  sectionHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginTop: spacing.sm },
  sectionTitle: { color: colors.textPrimary, fontSize: 18, fontWeight: '800', letterSpacing: -0.2 },
  sectionAction: { color: colors.primary, fontSize: 10, fontWeight: '800', letterSpacing: 1 },
  statusCard: { backgroundColor: colors.surfaceRaised, borderRadius: radius.card, paddingHorizontal: spacing.lg, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border, shadowColor: '#1D2B25', shadowOpacity: 0.06, shadowRadius: 12, shadowOffset: { width: 0, height: 5 }, elevation: 2 },
  statusRow: { minHeight: 58, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.md },
  statusLabel: { flex: 1, color: colors.textSecondary, fontSize: typeScale.body, fontWeight: '500' },
  statusValueWrap: { flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: spacing.sm, flexShrink: 1 },
  statusValue: { color: colors.textPrimary, fontSize: typeScale.footnote, fontWeight: '700', textAlign: 'right', flexShrink: 1 },
  divider: { height: StyleSheet.hairlineWidth, backgroundColor: colors.border },
  queueCallout: { minHeight: 74, flexDirection: 'row', alignItems: 'center', gap: spacing.md, backgroundColor: colors.surfaceRaised, paddingHorizontal: spacing.lg, paddingVertical: spacing.md, borderRadius: radius.card, borderWidth: 1, borderColor: colors.primaryLight, shadowColor: '#1D2B25', shadowOpacity: 0.06, shadowRadius: 12, shadowOffset: { width: 0, height: 5 }, elevation: 2 },
  queueIcon: { width: 40, height: 40, borderRadius: 13, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.primary },
  queueCopy: { flex: 1, gap: 3 },
  queueTitle: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '800' },
  queueSubtitle: { color: colors.textSecondary, fontSize: typeScale.footnote },
  demoNotice: { color: colors.textSecondary, fontSize: typeScale.caption, lineHeight: 17, paddingHorizontal: spacing.xs },
  bottomNav: { width: '94%', maxWidth: 680, minHeight: 72, alignSelf: 'center', flexDirection: 'row', backgroundColor: colors.surfaceRaised, borderWidth: 1, borderColor: colors.border, borderRadius: radius.panel, paddingTop: spacing.xs, paddingHorizontal: spacing.sm, marginBottom: spacing.sm, shadowColor: '#0D2119', shadowOpacity: 0.12, shadowRadius: 16, shadowOffset: { width: 0, height: 8 }, elevation: 8 },
  navButton: { flex: 1, minHeight: 58, alignItems: 'center', justifyContent: 'center', borderRadius: 15 },
  navIndicatorWrap: { height: 3, width: 48, alignItems: 'center', justifyContent: 'center', marginBottom: spacing.xs },
  navIndicator: { height: 3, width: 28, borderRadius: radius.round, backgroundColor: colors.accent },
  navContent: { minHeight: 42, flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 3 },
  navLabel: { color: colors.textSecondary, fontSize: 10, fontWeight: '700' },
  navActive: { color: colors.primary, fontWeight: '800' },
  navBadge: { minWidth: 20, height: 20, overflow: 'hidden', borderRadius: radius.round, textAlign: 'center', textAlignVertical: 'center', paddingHorizontal: spacing.xs, color: colors.accentInk, backgroundColor: colors.accent, fontSize: 11, fontWeight: '800' },
  backButton: { minHeight: 44, flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: spacing.xs, paddingRight: spacing.md },
  backText: { color: colors.primary, fontSize: typeScale.body, fontWeight: '700' },
  pageEyebrow: { color: colors.primary, fontSize: 11, fontWeight: '800', letterSpacing: 1, marginTop: spacing.xs },
  pageTitle: { color: colors.textPrimary, fontSize: 31, lineHeight: 37, fontWeight: '800', letterSpacing: -0.7 },
  pageSubtitle: { color: colors.textSecondary, fontSize: typeScale.body, lineHeight: 23, marginBottom: spacing.xs },
  stepProgress: { flexDirection: 'row', alignItems: 'center', marginTop: spacing.xs, marginBottom: spacing.sm, paddingHorizontal: spacing.xs },
  stepIndicator: { alignItems: 'center', gap: spacing.xs },
  stepNumber: { width: 28, height: 28, borderRadius: radius.round, textAlign: 'center', textAlignVertical: 'center', color: colors.textSecondary, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, fontWeight: '700', overflow: 'hidden' },
  stepNumberActive: { color: colors.onPrimary, backgroundColor: colors.primary, borderColor: colors.primary },
  stepLabel: { color: colors.textSecondary, fontSize: typeScale.caption },
  stepLabelActive: { color: colors.primary, fontWeight: '700' },
  stepConnector: { height: 2, flex: 1, marginHorizontal: spacing.md, backgroundColor: colors.border, marginBottom: spacing.md },
  stepConnectorActive: { backgroundColor: colors.primary },
  manualEntryToggle: { minHeight: 44, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: spacing.sm, borderRadius: radius.control, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.surface },
  manualEntryToggleText: { color: colors.primary, fontSize: typeScale.footnote, fontWeight: '600' },
  scanUnavailable: { backgroundColor: colors.surfaceRaised, borderRadius: radius.panel, padding: spacing.lg, gap: spacing.sm, marginTop: spacing.xs, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border, shadowColor: '#1D2B25', shadowOpacity: 0.05, shadowRadius: 10, shadowOffset: { width: 0, height: 5 }, elevation: 1 },
  scanUnavailableTitle: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '800' },
  scanUnavailableCopy: { color: colors.textSecondary, fontSize: typeScale.body, lineHeight: 21 },
  scannedStrip: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, padding: spacing.md, borderRadius: radius.control, backgroundColor: colors.successLight, borderWidth: 1, borderColor: colors.success },
  scannedCheck: { color: colors.success, fontSize: 16, fontWeight: '800' },
  scannedText: { flex: 1, color: colors.success, fontSize: typeScale.footnote, fontWeight: '700' },
  vehicleScanFeedback: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingVertical: spacing.sm },
  vehicleScanTitle: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '700', flex: 1 },
  trafficLevelGrid: { flexDirection: 'row', flexWrap: 'wrap', gap: spacing.sm },
  trafficLevelOption: { width: '48%', minHeight: 84, justifyContent: 'center', gap: 4, paddingHorizontal: spacing.md, borderRadius: radius.card, backgroundColor: colors.surfaceRaised, borderWidth: 1, borderColor: colors.border },
  trafficLevelSelected: { borderColor: colors.primary, backgroundColor: colors.primaryLight, shadowColor: '#0B392E', shadowOpacity: 0.08, shadowRadius: 8, shadowOffset: { width: 0, height: 4 }, elevation: 2 },
  trafficLevelLabel: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '800' },
  trafficLevelLabelSelected: { color: colors.primary, fontWeight: '800' },
  trafficLevelDetail: { color: colors.textSecondary, fontSize: typeScale.caption },
  trafficNoteInput: { minHeight: 76 },
  trafficHistoryHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginTop: spacing.md },
  spacedSection: { marginTop: spacing.sm },
  inlineWarning: { backgroundColor: colors.warningLight, paddingHorizontal: spacing.md, paddingVertical: spacing.sm, borderRadius: radius.control },
  inlineWarningText: { color: colors.textPrimary, fontSize: typeScale.footnote, lineHeight: 19 },
  optionRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingHorizontal: spacing.md, paddingVertical: spacing.md, minHeight: 68, borderRadius: radius.card, backgroundColor: colors.surfaceRaised, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  optionRowActive: { backgroundColor: colors.primaryLight, borderColor: colors.primary },
  checkbox: { width: 25, height: 25, borderRadius: 8, borderWidth: 1.5, borderColor: colors.textSecondary, alignItems: 'center', justifyContent: 'center' },
  checkboxActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  checkboxTick: { color: colors.onPrimary, fontSize: 14, fontWeight: '800', lineHeight: 17 },
  optionCopy: { flex: 1, gap: spacing.xs },
  optionTitle: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '700' },
  optionDetail: { color: colors.textSecondary, fontSize: typeScale.footnote, lineHeight: 19 },
  optionalText: { color: colors.textSecondary, fontSize: typeScale.footnote, fontWeight: '400' },
  noteInput: { minHeight: 104, maxHeight: 170, backgroundColor: colors.surfaceRaised, borderWidth: 1, borderColor: colors.border, borderRadius: radius.control, padding: spacing.md, color: colors.textPrimary, fontSize: typeScale.body, lineHeight: 22 },
  inputCounter: { color: colors.textSecondary, fontSize: typeScale.caption, textAlign: 'right', marginTop: -spacing.sm },
  queueSummary: { flexDirection: 'row', alignItems: 'center', gap: spacing.lg, padding: spacing.lg, borderRadius: radius.card, backgroundColor: colors.primary, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.primary },
  summaryNumber: { color: colors.onPrimary, fontSize: 28, fontWeight: '800' },
  summaryLabel: { color: colors.onPrimary, opacity: 0.75, fontSize: typeScale.caption, marginTop: spacing.xs },
  summarySeparator: { width: StyleSheet.hairlineWidth, height: 38, backgroundColor: 'rgba(255,255,255,0.28)' },
  emptyCard: { backgroundColor: colors.surfaceRaised, borderRadius: radius.panel, padding: spacing.xl, alignItems: 'center', marginTop: spacing.xs, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  emptyTitle: { color: colors.textPrimary, fontSize: 18, fontWeight: '800' },
  emptyCopy: { color: colors.textSecondary, fontSize: typeScale.body, lineHeight: 21, textAlign: 'center', marginTop: spacing.xs, maxWidth: 280 },
  secondaryButton: { minHeight: 52, borderRadius: 15, borderWidth: 1, borderColor: colors.primary, backgroundColor: colors.surfaceRaised, alignItems: 'center', justifyContent: 'center', paddingHorizontal: spacing.lg, marginTop: spacing.md },
  secondaryButtonText: { color: colors.primary, fontSize: typeScale.body, fontWeight: '800' },
  queueItem: { backgroundColor: colors.surfaceRaised, borderRadius: radius.card, paddingHorizontal: spacing.md, paddingVertical: spacing.sm, gap: spacing.xs, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border, shadowColor: '#1D2B25', shadowOpacity: 0.04, shadowRadius: 8, shadowOffset: { width: 0, height: 4 }, elevation: 1 },
  queueItemMain: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, minHeight: 68 },
  queueItemCopy: { flex: 1, gap: spacing.xs },
  queueItemTitle: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '800' },
  queueItemMeta: { color: colors.textSecondary, fontSize: typeScale.footnote },
  queueState: { alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingHorizontal: spacing.sm, paddingVertical: 6, borderRadius: radius.round },
  queueStatePending: { backgroundColor: colors.warningLight },
  queueStateAccepted: { backgroundColor: colors.successLight },
  queueStateText: { fontSize: typeScale.caption, fontWeight: '700' },
  queueStateTextPending: { color: colors.warningText },
  queueStateTextAccepted: { color: colors.success },
  simulateLink: { minHeight: 44, alignItems: 'center', justifyContent: 'center', borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  simulateLinkText: { color: colors.primary, fontSize: typeScale.footnote, fontWeight: '800' },
  identityPanel: { backgroundColor: colors.surfaceRaised, borderRadius: radius.card, padding: spacing.lg, gap: spacing.sm, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  identityCode: { color: colors.textPrimary, fontSize: 26, lineHeight: 32, fontWeight: '800' },
  identityMeta: { color: colors.textSecondary, fontSize: typeScale.footnote },
  localId: { color: colors.textSecondary, fontSize: typeScale.caption, lineHeight: 18, fontFamily: Platform.OS === 'ios' ? 'Menlo' : 'monospace' },
  detailStateCard: { backgroundColor: colors.surfaceRaised, padding: spacing.md, borderRadius: radius.card, gap: spacing.sm, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  detailStateNote: { color: colors.textSecondary, fontSize: typeScale.footnote, lineHeight: 19 },
  dataPanel: { backgroundColor: colors.surfaceRaised, borderRadius: radius.card, paddingHorizontal: spacing.lg, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  detailField: { minHeight: 54, justifyContent: 'center', paddingVertical: spacing.sm, gap: 2 },
  detailFieldLabel: { color: colors.textSecondary, fontSize: typeScale.caption },
  detailFieldValue: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '600' },
  detailFieldValueProminent: { fontSize: 18, fontWeight: '800' },
  emptyInfraction: { backgroundColor: colors.surfaceRaised, padding: spacing.lg, borderRadius: radius.card, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  emptyInfractionTitle: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '800' },
  emptyInfractionCopy: { color: colors.textSecondary, fontSize: typeScale.footnote, lineHeight: 19, marginTop: spacing.xs },
  notePreview: { backgroundColor: colors.surfaceRaised, borderRadius: radius.card, padding: spacing.md, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  notePreviewLabel: { color: colors.textSecondary, fontSize: typeScale.caption, fontWeight: '700' },
  notePreviewText: { color: colors.textPrimary, fontSize: typeScale.body, lineHeight: 21, marginTop: spacing.xs },
});
