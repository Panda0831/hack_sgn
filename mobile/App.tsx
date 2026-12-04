import { StatusBar } from 'expo-status-bar';
import * as Location from 'expo-location';
import { CameraView, useCameraPermissions } from 'expo-camera';
import { useCallback, useEffect, useRef, useState } from 'react';
import { Ionicons } from '@expo/vector-icons';
import {
  AccessibilityInfo,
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
import { ControlDraft, Driver, InfractionCode, QueuedControl, ScanVerification, Screen, Vehicle } from './src/domain';
import { AgentLoginScreen } from './src/AgentLoginScreen';
import { ScanResultScreen } from './src/ScanResultScreen';
import {
  type AgentAccount,
  isApiConfigured,
  loginControlAgent,
  logoutControlAgent,
  restoreControlAgentSession,
} from './src/authService';
import { mockDriver, mockVehicle } from './src/mockData';
import { createQueuedControl, formatControlDate, simulateAcknowledgement } from './src/mockControlService';
import { pushControl } from './src/controlService';
import { pullAndCacheSyncSnapshot, verifyQrTokens } from './src/syncService';
import { loadControlQueue, saveControlQueue } from './src/syncQueue';
import { TukTukRide } from './src/TukTukRide';
import { colors, radius, spacing, typeScale } from './src/theme';
import {
  createInspection,
  createTrafficCount,
  getUnreadNotificationCount,
  listInspections,
  listNotifications,
  listTrafficCounts,
  markAllNotificationsRead,
  markNotificationRead,
  pullSyncSnapshot,
  verifyQR,
  type Inspection,
  type NotificationItem,
  type TrafficCount,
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
  const [vehicleTokenInput, setVehicleTokenInput] = useState('');
  const [driverTokenInput, setDriverTokenInput] = useState('');
  const [infractions, setInfractions] = useState<InfractionCode[]>([]);
  const [note, setNote] = useState('');
  const [queue, setQueue] = useState<QueuedControl[]>([]);
  const [selectedControlId, setSelectedControlId] = useState<string | null>(null);
  const [loadingLabel, setLoadingLabel] = useState<string | null>(null);
  const [showTransitionRide, setShowTransitionRide] = useState(false);
  const [reduceMotion, setReduceMotion] = useState(false);
  const savingRef = useRef(false);
  const [unreadNotifications, setUnreadNotifications] = useState(0);
  const [trafficCounts, setTrafficCounts] = useState<TrafficCount[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [inspectionHistory, setInspectionHistory] = useState<Inspection[]>([]);
  const [syncSnapshotAt, setSyncSnapshotAt] = useState<string | null>(null);
  const firstScreenRef = useRef(true);
  const pendingActionRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const screenProgress = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    let active = true;
    restoreControlAgentSession()
      .then((account) => {
        if (active) setAgent(account);
        if (account) {
          void pullAndCacheSyncSnapshot().catch(() => undefined);
        }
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
    let active = true;
    loadControlQueue()
      .then((savedQueue) => {
        if (active) setQueue(savedQueue);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    void saveControlQueue(queue).catch(() => undefined);
  }, [queue]);

  useEffect(() => {
    if (!agent) return;
    let active = true;
    void Promise.all([
      getUnreadNotificationCount().then((value) => active && setUnreadNotifications(value.count)).catch(() => undefined),
      pullSyncSnapshot().then((snapshot) => active && setSyncSnapshotAt(snapshot.snapshot_at)).catch(() => undefined),
    ]);
    return () => { active = false; };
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

  useEffect(() => () => {
    if (pendingActionRef.current) clearTimeout(pendingActionRef.current);
  }, []);

  const finishTransitionRide = useCallback(() => setShowTransitionRide(false), []);

  function navigate(nextScreen: Screen) {
    if (pendingActionRef.current) clearTimeout(pendingActionRef.current);
    pendingActionRef.current = null;
    setLoadingLabel(null);
    savingRef.current = false;
    setScreen(nextScreen);
  }

  function runWithTukTuk(label: string, action: () => void) {
    if (pendingActionRef.current) clearTimeout(pendingActionRef.current);
    setLoadingLabel(label);
    pendingActionRef.current = setTimeout(() => {
      pendingActionRef.current = null;
      setLoadingLabel(null);
      action();
    }, reduceMotion ? 220 : 720);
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
      void pullAndCacheSyncSnapshot().catch(() => undefined);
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
      `${agent.email}\nHabilitation : ${agent.role === 'POLICE' ? 'Agent de contrôle' : agent.role}${queue.length ? `\n\nLa déconnexion effacera les ${queue.length} contrôle(s) conservés en mémoire dans cette session.` : ''}`,
      [
        { text: 'Fermer', style: 'cancel' },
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

  function startControl() {
    savingRef.current = false;
    setVehicle(null);
    setDriver(null);
    setVerification(undefined);
    setVehicleTokenInput('');
    setDriverTokenInput('');
    setInfractions([]);
    setNote('');
    navigate('scanVehicle');
  }

  function scanDemoVehicle() {
    runWithTukTuk('Lecture du QR véhicule…', () => {
      setVehicle(mockVehicle);
      navigate('scanDriver');
    });
  }

  function scanDemoDriver() {
    runWithTukTuk('Lecture de la carte conducteur…', () => {
      setDriver(mockDriver);
      if (mockVehicle.qrToken && mockDriver.qrToken) {
        void verifyQrTokens(mockVehicle.qrToken, mockDriver.qrToken)
          .then(setVerification)
          .catch(() => setVerification({
            result: 'UNKNOWN',
            source: 'offline_cache',
            checkedAt: new Date().toISOString(),
            reasonCodes: ['COMPLIANCE_UNKNOWN'],
            assignmentStatus: 'UNKNOWN',
          }));
      }
      navigate('result');
    });
  }

  async function submitVehicleToken(token: string) {
    if (!token.trim()) return Alert.alert('Jeton requis', 'Collez le QR du véhicule.');
    setVehicleTokenInput(token.trim());
    setVehicle({ id: 'pending-vehicle', code: 'QR véhicule', type: 'Tuk-tuk', color: 'Inconnu', plate: 'À vérifier', zone: 'Inconnue', qrToken: token.trim() });
    navigate('scanDriver');
  }

  async function submitDriverToken(token: string) {
    if (!token.trim()) return Alert.alert('Jeton requis', 'Collez le QR du conducteur.');
    if (!vehicle) return;
    setLoadingLabel('Vérification des QR…');
    try {
      const result = await verifyQR(vehicle.qrToken ?? '', token.trim());
      setDriver({ id: result.driver_id ?? 'unknown-driver', displayName: 'Conducteur vérifié', cardNumber: result.driver_id ? result.driver_id.slice(0, 8) : 'QR inconnu', certificate: result.result === 'COMPLIANT' ? 'Valide' : 'À renouveler', qrToken: token.trim() });
      setVerification({ result: result.result, source: 'server', checkedAt: result.checked_at, reasonCodes: result.reason_codes, assignmentStatus: result.reason_codes.some((code) => code.includes('ASSIGNMENT')) ? 'INVALID' : 'VALID' });
      navigate('result');
    } catch (error) {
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
      if (permission.granted) {
        const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
        location = { longitude: position.coords.longitude, latitude: position.coords.latitude };
      }
    } catch {
      location = undefined;
    }
    setLoadingLabel(null);

    const draft: ControlDraft = { vehicle, driver, infractions, note: note.trim(), location };
    const created = createQueuedControl(draft);
    created.id = createUuid();
    runWithTukTuk('Enregistrement du contrôle…', () => {
      setQueue((current) => [created, ...current]);
      setSelectedControlId(created.id);
      navigate('controlDetail');
      if (vehicle.qrToken && driver.qrToken && location) {
        void createInspection({
          client_id: created.id,
          vehicle_token: vehicle.qrToken,
          driver_token: driver.qrToken,
          inspected_at: created.createdAt,
          location: { type: 'Point', coordinates: [location.longitude, location.latitude] },
        }).then(() => {
          setQueue((current) => current.map((item) => item.id === created.id ? { ...item, syncState: 'accepted', syncError: undefined } : item));
        }).catch((error: unknown) => {
          const message = error instanceof Error ? error.message : 'Échec de l’envoi direct.';
          setQueue((current) => current.map((item) => item.id === created.id ? { ...item, syncError: message } : item));
        });
      }
    });
  }

  function acknowledgeDemo(controlId: string) {
    Alert.alert(
      'Simulation uniquement',
      'Aucun serveur n’est appelé. Cette action montre seulement à quoi ressemblera un accusé de réception.',
      [
        { text: 'Annuler', style: 'cancel' },
        {
          text: 'Afficher l’accusé simulé',
          onPress: () =>
            setQueue((current) =>
              current.map((item) => (item.id === controlId ? simulateAcknowledgement(item) : item)),
            ),
        },
      ],
    );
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

  async function submitTrafficCount(duration: 5 | 10 | 15, tukCount: number, cycloCount: number, zone: string) {
    setLoadingLabel('Enregistrement du comptage…');
    try {
      const permission = await Location.requestForegroundPermissionsAsync();
      if (!permission.granted) throw new Error('Autorisez la position pour enregistrer un comptage.');
      const position = await Location.getCurrentPositionAsync({ accuracy: Location.Accuracy.Balanced });
      await createTrafficCount({
        started_at: new Date().toISOString(),
        duration_minutes: duration,
        tuk_count: tukCount,
        cyclo_count: cycloCount,
        zone,
        location: { type: 'Point', coordinates: [position.coords.longitude, position.coords.latitude] },
      });
      await refreshEndpointData();
      Alert.alert('Comptage enregistré', 'Le relevé a été envoyé au serveur.');
    } catch (error) {
      Alert.alert('Comptage non enregistré', error instanceof Error ? error.message : 'Échec de l’envoi.');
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
        setQueue((current) => current.map((item) => item.id === controlId ? { ...item, syncState: 'accepted', syncError: undefined } : item));
      } else {
        setQueue((current) => current.map((item) => item.id === controlId ? { ...item, syncError: result.reason_code ?? 'Le serveur a refusé le contrôle.' } : item));
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Échec de la synchronisation.';
      setQueue((current) => current.map((item) => item.id === controlId ? { ...item, syncError: message } : item));
      Alert.alert('Contrôle non envoyé', message);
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
            <Image source={require('./assets/logo.jpg')} style={styles.topBarLogo} accessibilityLabel="Logo Mobi’501" />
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
                pendingCount={pendingCount}
                onStart={startControl}
                onOpenQueue={() => navigate('queue')}
              />
            )}
            {screen === 'traffic' && <TrafficScreen counts={trafficCounts} onSubmit={submitTrafficCount} onRefresh={refreshEndpointData} onBack={() => navigate('home')} />}
            {screen === 'notifications' && <NotificationsScreen items={notifications} unreadCount={unreadNotifications} onRead={readNotification} onReadAll={readAllNotifications} onRefresh={refreshEndpointData} onBack={() => navigate('home')} />}
            {screen === 'inspectionHistory' && <InspectionHistoryScreen items={inspectionHistory} onRefresh={refreshEndpointData} onBack={() => navigate('home')} />}
            {screen === 'scanVehicle' && <ScanScreen kind="vehicle" onScan={scanDemoVehicle} onSubmitToken={submitVehicleToken} onBack={() => navigate('home')} />}
            {screen === 'scanDriver' && (
              <ScanScreen
                kind="driver"
                scannedItem={vehicle ? `${vehicle.type} · ${vehicle.code}` : undefined}
                onScan={scanDemoDriver}
                onSubmitToken={submitDriverToken}
                onBack={() => navigate('scanVehicle')}
              />
            )}
            {screen === 'result' && vehicle && driver && (
              <ScanResultScreen
                vehicle={vehicle}
                driver={driver}
                verification={verification}
                onRescan={() => navigate('scanVehicle')}
                onContinue={() => navigate('newControl')}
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
                onOpen={openControl}
                onAcknowledge={syncControl}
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

function HomeScreen({ isControlAgent, pendingCount, onStart, onOpenQueue }: { isControlAgent: boolean; pendingCount: number; onStart: () => void; onOpenQueue: () => void }) {
  return (
    <>
      <View style={styles.heroCard}>
        <Text style={styles.heroTitle}>Bonjour</Text>
        <Text style={styles.heroCopy}>Votre session est active. Vous pouvez commencer un contrôle.</Text>
        <Pressable
          style={({ pressed }) => [styles.primaryButton, pressed && styles.pressed]}
          onPress={onStart}
          accessibilityRole="button"
        >
          <AppIcon name="scan-outline" size={20} tone="inverse" />
          <Text style={styles.primaryButtonText}>Commencer un contrôle</Text>
        </Pressable>
      </View>

      <View style={styles.sectionHeader}>
        <Text style={styles.sectionTitle}>Compte et synchronisation</Text>
      </View>
      <View style={styles.statusCard}>
        <StatusRow label="Compte" value="Connecté" valueColor={colors.success} dotColor={colors.success} />
        <View style={styles.divider} />
        <StatusRow label="Habilitation" value={isControlAgent ? 'Agent de contrôle' : 'Non reconnue'} />
        <View style={styles.divider} />
        <StatusRow label="Envoi des contrôles" value="Mode démonstration" valueColor={colors.warningText} />
      </View>

      <Pressable
        style={({ pressed }) => [styles.queueCallout, pressed && styles.calloutPressed]}
        onPress={onOpenQueue}
        accessibilityRole="button"
        accessibilityLabel={pendingCount ? `File d'envoi, ${pendingCount} contrôle en attente` : 'File d’envoi, aucun contrôle en attente'}
      >
        <AppIcon name="cloud-upload-outline" size={22} />
        <View style={styles.queueCopy}>
          <Text style={styles.queueTitle}>File d’envoi</Text>
          <Text style={styles.queueSubtitle}>{pendingCount ? `${pendingCount} contrôle${pendingCount > 1 ? 's' : ''} en attente` : 'Aucun contrôle en attente'}</Text>
        </View>
        <AppIcon name="chevron-forward" size={19} tone="secondary" />
      </Pressable>
      <DemoNotice text="Les contrôles sont conservés en mémoire et ne sont pas envoyés au serveur." />
    </>
  );
}

function TrafficScreen({ counts, onSubmit, onRefresh, onBack }: { counts: TrafficCount[]; onSubmit: (duration: 5 | 10 | 15, tuk: number, cyclo: number, zone: string) => Promise<void>; onRefresh: () => Promise<void>; onBack: () => void }) {
  const [duration, setDuration] = useState<5 | 10 | 15>(5);
  const [tuk, setTuk] = useState('0');
  const [cyclo, setCyclo] = useState('0');
  const [zone, setZone] = useState('');
  return <>
    <BackButton label="Retour" onPress={onBack} />
    <Text style={styles.pageEyebrow}>Mobilité</Text><Text style={styles.pageTitle}>Comptage de trafic</Text>
    <Text style={styles.sectionTitle}>Durée</Text>
    <View style={{ flexDirection: 'row', gap: spacing.sm }}>{([5, 10, 15] as const).map((value) => <Pressable key={value} style={[styles.secondaryButton, { flex: 1 }, duration === value && styles.optionRowActive]} onPress={() => setDuration(value)}><Text style={styles.secondaryButtonText}>{value} min</Text></Pressable>)}</View>
    <Text style={[styles.sectionTitle, styles.spacedSection]}>Véhicules observés</Text>
    <TextInput style={styles.noteInput} value={tuk} onChangeText={setTuk} keyboardType="number-pad" placeholder="Nombre de tuk-tuks" />
    <TextInput style={[styles.noteInput, { marginTop: spacing.sm }]} value={cyclo} onChangeText={setCyclo} keyboardType="number-pad" placeholder="Nombre de cyclo-pousses" />
    <TextInput style={[styles.noteInput, { marginTop: spacing.sm }]} value={zone} onChangeText={setZone} placeholder="Zone (facultatif)" />
    <Pressable style={[styles.primaryButton, { marginTop: spacing.md }]} onPress={() => void onSubmit(duration, Number(tuk) || 0, Number(cyclo) || 0, zone.trim())}><Text style={styles.primaryButtonText}>Envoyer le comptage</Text></Pressable>
    <Pressable style={[styles.secondaryButton, { marginTop: spacing.sm }]} onPress={() => void onRefresh()}><Text style={styles.secondaryButtonText}>Actualiser les derniers relevés</Text></Pressable>
    <Text style={[styles.sectionTitle, styles.spacedSection]}>Derniers relevés</Text>
    {counts.map((count) => <View key={count.id} style={styles.queueItem}><Text style={styles.queueItemTitle}>{count.tuk_count} tuk-tuk · {count.cyclo_count} cyclo</Text><Text style={styles.queueItemMeta}>{count.duration_minutes} min · {count.zone || 'Sans zone'}</Text></View>)}
  </>;
}

function NotificationsScreen({ items, unreadCount, onRead, onReadAll, onRefresh, onBack }: { items: NotificationItem[]; unreadCount: number; onRead: (id: string) => Promise<void>; onReadAll: () => Promise<void>; onRefresh: () => Promise<void>; onBack: () => void }) {
  return <>
    <BackButton label="Retour" onPress={onBack} />
    <Text style={styles.pageEyebrow}>Notifications</Text><Text style={styles.pageTitle}>Alertes</Text>
    <Text style={styles.pageSubtitle}>{unreadCount} notification{unreadCount > 1 ? 's' : ''} non lue{unreadCount > 1 ? 's' : ''}</Text>
    <View style={{ flexDirection: 'row', gap: spacing.sm }}><Pressable style={[styles.secondaryButton, { flex: 1 }]} onPress={() => void onReadAll()}><Text style={styles.secondaryButtonText}>Tout lire</Text></Pressable><Pressable style={[styles.secondaryButton, { flex: 1 }]} onPress={() => void onRefresh()}><Text style={styles.secondaryButtonText}>Actualiser</Text></Pressable></View>
    {items.map((item) => <Pressable key={item.id} style={[styles.queueItem, item.read_at ? undefined : styles.optionRowActive]} onPress={() => item.read_at ? undefined : void onRead(item.id)}><Text style={styles.queueItemTitle}>{item.message}</Text><Text style={styles.queueItemMeta}>{item.type} · {item.read_at ? 'Lue' : 'Non lue'}</Text></Pressable>)}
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

function ScanScreen({
  kind,
  scannedItem,
  onScan,
  onSubmitToken,
  onBack,
}: {
  kind: 'vehicle' | 'driver';
  scannedItem?: string;
  onScan: () => void;
  onSubmitToken: (token: string) => Promise<void>;
  onBack: () => void;
}) {
  const isVehicle = kind === 'vehicle';
  const [permission, requestPermission] = useCameraPermissions();
  const [scanLocked, setScanLocked] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [token, setToken] = useState('');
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
      <View style={styles.scanUnavailable}>
        <Text style={styles.scanUnavailableTitle}>Saisie manuelle</Text>
        <Text style={styles.scanUnavailableCopy}>Si la caméra ne fonctionne pas, collez le token signé.</Text>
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
      </View>
      <Pressable style={({ pressed }) => [styles.primaryButton, pressed && styles.pressed]} onPress={() => void onSubmitToken(token)} accessibilityRole="button">
        <Text style={styles.primaryButtonText}>Vérifier ce jeton</Text>
      </Pressable>
      <Pressable style={({ pressed }) => [styles.secondaryButton, pressed && styles.pressed]} onPress={onScan} accessibilityRole="button">
        <Text style={styles.secondaryButtonText}>{isVehicle ? 'Utiliser un véhicule de démonstration' : 'Utiliser un conducteur de démonstration'}</Text>
      </Pressable>
      <DemoNotice text="Le QR est lu par la caméra et vérifié par le serveur." />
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
      <Text style={styles.pageSubtitle}>Le contrôle restera dans cette session. L’envoi serveur n’est pas encore disponible.</Text>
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
      <View style={styles.inlineWarning}><Text style={styles.inlineWarningText}>Aucune donnée GPS ou photo n’est enregistrée dans cette démonstration.</Text></View>
      <Pressable style={({ pressed }) => [styles.primaryButton, pressed && styles.pressed]} onPress={onSave} accessibilityRole="button">
        <Text style={styles.primaryButtonText}>Enregistrer hors ligne</Text>
      </Pressable>
    </>
  );
}

function QueueScreen({
  queue,
  onOpen,
  onAcknowledge,
  onStart,
}: {
  queue: QueuedControl[];
  onOpen: (control: QueuedControl) => void;
  onAcknowledge: (id: string) => void;
  onStart: () => void;
}) {
  const pending = queue.filter((item) => item.syncState === 'pending').length;
  return (
    <>
      <Text style={styles.pageEyebrow}>File d’envoi</Text>
      <Text style={styles.pageTitle}>Contrôles en attente</Text>
      <Text style={styles.pageSubtitle}>Les contrôles sont gardés dans cette session en attendant l’intégration de l’envoi serveur.</Text>
      <View style={styles.queueSummary}>
        <View><Text style={styles.summaryNumber}>{pending}</Text><Text style={styles.summaryLabel}>À envoyer</Text></View>
        <View style={styles.summarySeparator} />
        <View><Text style={styles.summaryNumber}>{queue.length - pending}</Text><Text style={styles.summaryLabel}>Acquittés en démo</Text></View>
      </View>
      {queue.length === 0 ? (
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
              <Pressable style={({ pressed }) => [styles.simulateLink, pressed && styles.rowPressed]} onPress={() => onAcknowledge(control.id)} accessibilityRole="button">
                <Text style={styles.simulateLinkText}>Simuler un accusé de réception</Text>
              </Pressable>
            ) : null}
          </View>
        ))
      )}
      <DemoNotice text="Cette file disparaît à la fermeture de la session." />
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
            : control.syncState === 'demo_accepted'
              ? 'Cet acquittement est simulé. Le serveur ne l’a pas confirmé.'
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
      <Text style={styles.detailStateNote}>Dernière synchronisation du registre : indisponible dans cette version.</Text>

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

function StatusRow({ label, value, valueColor = colors.textPrimary, dotColor }: { label: string; value: string; valueColor?: ColorValue; dotColor?: ColorValue }) {
  return <View style={styles.statusRow}><Text style={styles.statusLabel}>{label}</Text><View style={styles.statusValueWrap}>{dotColor ? <View style={[styles.statusDot, { backgroundColor: dotColor }]} /> : null}<Text style={[styles.statusValue, { color: valueColor }]}>{value}</Text></View></View>;
}

function QueueState({ state }: { state: QueuedControl['syncState'] }) {
  const accepted = state === 'accepted' || state === 'demo_accepted';
  return (
    <View style={[styles.queueState, accepted ? styles.queueStateAccepted : styles.queueStatePending]}>
      <View style={[styles.stateDot, accepted ? styles.stateDotAccepted : styles.stateDotPending]} />
      <Text style={[styles.queueStateText, accepted ? styles.queueStateTextAccepted : styles.queueStateTextPending]}>
        {state === 'accepted' ? 'Acquitté par le serveur' : state === 'demo_accepted' ? 'Acquitté en simulation' : 'En attente locale'}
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
    ? '#FFFFFF'
    : tone === 'secondary'
      ? (isDark ? '#A5B0AB' : '#697571')
      : (isDark ? '#80C8AE' : '#176B57');
  return <Ionicons name={name} size={size} color={color} />;
}

const styles = StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: colors.background },
  appShell: { flex: 1, backgroundColor: colors.background },
  topBar: { width: '100%', maxWidth: 680, minHeight: 60, alignSelf: 'center', flexDirection: 'row', alignItems: 'center', paddingHorizontal: spacing.xl, paddingVertical: spacing.sm, gap: spacing.md },
  topBarLogo: { width: 42, height: 42, borderRadius: radius.control },
  topBarTitleWrap: { flex: 1, gap: 2 },
  topBarTitle: { color: colors.textPrimary, fontSize: 17, fontWeight: '700' },
  topBarSubtitle: { color: colors.textSecondary, fontSize: typeScale.caption },
  settingsButton: { width: 44, height: 44, borderRadius: radius.round, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.primaryLight },
  sessionLoading: { flex: 1, alignItems: 'center', justifyContent: 'center' },
  rideOverlay: { position: 'absolute', top: 0, right: 0, bottom: 0, left: 0, zIndex: 20, alignItems: 'center', justifyContent: 'center', paddingHorizontal: spacing.xl, backgroundColor: 'rgba(0, 0, 0, 0.18)' },
  rideCard: { width: '100%', maxWidth: 360, minHeight: 82, justifyContent: 'center', paddingHorizontal: spacing.md, paddingVertical: spacing.sm, borderRadius: radius.panel, backgroundColor: colors.surface, shadowColor: '#000000', shadowOpacity: 0.1, shadowRadius: 14, shadowOffset: { width: 0, height: 5 }, elevation: 4 },
  content: { width: '100%', maxWidth: 680, alignSelf: 'center', paddingHorizontal: spacing.xl, paddingTop: spacing.lg, paddingBottom: spacing.xxl, gap: spacing.lg },
  heroCard: { paddingTop: spacing.xs, paddingBottom: spacing.sm },
  heroTitle: { color: colors.textPrimary, fontSize: 30, lineHeight: 36, fontWeight: '700', letterSpacing: -0.4 },
  heroCopy: { color: colors.textSecondary, fontSize: typeScale.body, lineHeight: 22, marginTop: spacing.xs, maxWidth: 340 },
  primaryButton: { minHeight: 56, borderRadius: radius.control, backgroundColor: colors.primary, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: spacing.sm, paddingHorizontal: spacing.lg, marginTop: spacing.lg },
  primaryButtonText: { color: '#FFFFFF', fontSize: typeScale.body, fontWeight: '600' },
  pressed: { opacity: 0.82 },
  iconPressed: { opacity: 0.72 },
  rowPressed: { backgroundColor: colors.primaryLight },
  navPressed: { opacity: 0.72 },
  calloutPressed: { backgroundColor: colors.primaryLight },
  sectionHeader: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'baseline', marginTop: spacing.xs },
  sectionTitle: { color: colors.textPrimary, fontSize: 17, fontWeight: '600' },
  statusCard: { backgroundColor: colors.surface, borderRadius: radius.card, paddingHorizontal: spacing.lg, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  statusRow: { minHeight: 52, flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', gap: spacing.md },
  statusLabel: { flex: 1, color: colors.textSecondary, fontSize: typeScale.body },
  statusValueWrap: { flexDirection: 'row', alignItems: 'center', justifyContent: 'flex-end', gap: spacing.sm, flexShrink: 1 },
  statusValue: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '500', textAlign: 'right', flexShrink: 1 },
  statusDot: { width: 8, height: 8, borderRadius: 4 },
  divider: { height: StyleSheet.hairlineWidth, backgroundColor: colors.border },
  queueCallout: { minHeight: 70, flexDirection: 'row', alignItems: 'center', gap: spacing.md, backgroundColor: colors.surface, paddingHorizontal: spacing.lg, paddingVertical: spacing.md, borderRadius: radius.card, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  queueCopy: { flex: 1, gap: 3 },
  queueTitle: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '600' },
  queueSubtitle: { color: colors.textSecondary, fontSize: typeScale.footnote },
  demoNotice: { color: colors.textSecondary, fontSize: typeScale.caption, lineHeight: 17, paddingHorizontal: spacing.xs },
  bottomNav: { width: '100%', maxWidth: 680, minHeight: 62, alignSelf: 'center', flexDirection: 'row', backgroundColor: colors.surface, borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border, paddingTop: spacing.xs, paddingHorizontal: spacing.sm },
  navButton: { flex: 1, minHeight: 54, alignItems: 'center', justifyContent: 'center' },
  navIndicatorWrap: { height: 3, width: 48, alignItems: 'center', justifyContent: 'center', marginBottom: spacing.xs },
  navIndicator: { height: 3, width: 28, borderRadius: radius.round, backgroundColor: colors.primary },
  navContent: { minHeight: 40, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', gap: spacing.sm },
  navLabel: { color: colors.textSecondary, fontSize: typeScale.caption, fontWeight: '500' },
  navActive: { color: colors.primary, fontWeight: '700' },
  navBadge: { minWidth: 20, height: 20, overflow: 'hidden', borderRadius: radius.round, textAlign: 'center', textAlignVertical: 'center', paddingHorizontal: spacing.xs, color: colors.warning, backgroundColor: colors.warningLight, fontSize: 11, fontWeight: '700' },
  backButton: { minHeight: 44, flexDirection: 'row', alignItems: 'center', alignSelf: 'flex-start', gap: spacing.xs, paddingRight: spacing.md },
  backText: { color: colors.primary, fontSize: typeScale.body, fontWeight: '500' },
  pageEyebrow: { color: colors.textSecondary, fontSize: typeScale.footnote, fontWeight: '500', marginTop: spacing.xs },
  pageTitle: { color: colors.textPrimary, fontSize: 28, lineHeight: 34, fontWeight: '700', letterSpacing: -0.4 },
  pageSubtitle: { color: colors.textSecondary, fontSize: typeScale.body, lineHeight: 22, marginBottom: spacing.xs },
  scanUnavailable: { backgroundColor: colors.surface, borderRadius: radius.card, padding: spacing.lg, gap: spacing.sm, marginTop: spacing.xs, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  scanUnavailableTitle: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '600' },
  scanUnavailableCopy: { color: colors.textSecondary, fontSize: typeScale.body, lineHeight: 21 },
  scannedStrip: { flexDirection: 'row', alignItems: 'center', gap: spacing.sm, padding: spacing.md, borderRadius: radius.control, backgroundColor: colors.successLight },
  scannedCheck: { color: colors.success, fontSize: 16, fontWeight: '700' },
  scannedText: { flex: 1, color: colors.success, fontSize: typeScale.footnote, fontWeight: '600' },
  spacedSection: { marginTop: spacing.sm },
  inlineWarning: { backgroundColor: colors.warningLight, paddingHorizontal: spacing.md, paddingVertical: spacing.sm, borderRadius: radius.control },
  inlineWarningText: { color: colors.textPrimary, fontSize: typeScale.footnote, lineHeight: 19 },
  optionRow: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, paddingHorizontal: spacing.md, paddingVertical: spacing.md, minHeight: 64, borderRadius: radius.card, backgroundColor: colors.surface, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  optionRowActive: { backgroundColor: colors.primaryLight, borderColor: colors.primary },
  checkbox: { width: 24, height: 24, borderRadius: 6, borderWidth: 1.5, borderColor: colors.textSecondary, alignItems: 'center', justifyContent: 'center' },
  checkboxActive: { backgroundColor: colors.primary, borderColor: colors.primary },
  checkboxTick: { color: '#FFFFFF', fontSize: 14, fontWeight: '700', lineHeight: 17 },
  optionCopy: { flex: 1, gap: spacing.xs },
  optionTitle: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '500' },
  optionDetail: { color: colors.textSecondary, fontSize: typeScale.footnote, lineHeight: 19 },
  optionalText: { color: colors.textSecondary, fontSize: typeScale.footnote, fontWeight: '400' },
  noteInput: { minHeight: 104, maxHeight: 170, backgroundColor: colors.surface, borderWidth: 1, borderColor: colors.border, borderRadius: radius.control, padding: spacing.md, color: colors.textPrimary, fontSize: typeScale.body, lineHeight: 22 },
  inputCounter: { color: colors.textSecondary, fontSize: typeScale.caption, textAlign: 'right', marginTop: -spacing.sm },
  queueSummary: { flexDirection: 'row', alignItems: 'center', gap: spacing.lg, padding: spacing.lg, borderRadius: radius.card, backgroundColor: colors.surface, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  summaryNumber: { color: colors.textPrimary, fontSize: 25, fontWeight: '600' },
  summaryLabel: { color: colors.textSecondary, fontSize: typeScale.caption, marginTop: spacing.xs },
  summarySeparator: { width: StyleSheet.hairlineWidth, height: 38, backgroundColor: colors.border },
  emptyCard: { backgroundColor: colors.surface, borderRadius: radius.card, padding: spacing.xl, alignItems: 'center', marginTop: spacing.xs, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  emptyTitle: { color: colors.textPrimary, fontSize: 17, fontWeight: '600' },
  emptyCopy: { color: colors.textSecondary, fontSize: typeScale.body, lineHeight: 21, textAlign: 'center', marginTop: spacing.xs, maxWidth: 280 },
  secondaryButton: { minHeight: 50, borderRadius: radius.control, borderWidth: 1, borderColor: colors.primary, backgroundColor: colors.surface, alignItems: 'center', justifyContent: 'center', paddingHorizontal: spacing.lg, marginTop: spacing.md },
  secondaryButtonText: { color: colors.primary, fontSize: typeScale.body, fontWeight: '600' },
  queueItem: { backgroundColor: colors.surface, borderRadius: radius.card, paddingHorizontal: spacing.md, paddingVertical: spacing.xs, gap: spacing.xs, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  queueItemMain: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, minHeight: 68 },
  queueItemCopy: { flex: 1, gap: spacing.xs },
  queueItemTitle: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '600' },
  queueItemMeta: { color: colors.textSecondary, fontSize: typeScale.footnote },
  queueState: { alignSelf: 'flex-start', flexDirection: 'row', alignItems: 'center', gap: spacing.sm, paddingHorizontal: spacing.sm, paddingVertical: 6, borderRadius: radius.round },
  queueStatePending: { backgroundColor: colors.warningLight },
  queueStateAccepted: { backgroundColor: colors.successLight },
  stateDot: { width: 8, height: 8, borderRadius: 4 },
  stateDotPending: { backgroundColor: colors.warning },
  stateDotAccepted: { backgroundColor: colors.success },
  queueStateText: { fontSize: typeScale.caption, fontWeight: '600' },
  queueStateTextPending: { color: colors.warningText },
  queueStateTextAccepted: { color: colors.success },
  simulateLink: { minHeight: 44, alignItems: 'center', justifyContent: 'center', borderTopWidth: StyleSheet.hairlineWidth, borderTopColor: colors.border },
  simulateLinkText: { color: colors.primary, fontSize: typeScale.footnote, fontWeight: '600' },
  identityPanel: { backgroundColor: colors.surface, borderRadius: radius.card, padding: spacing.lg, gap: spacing.sm, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  identityCode: { color: colors.textPrimary, fontSize: 24, lineHeight: 30, fontWeight: '700' },
  identityMeta: { color: colors.textSecondary, fontSize: typeScale.footnote },
  localId: { color: colors.textSecondary, fontSize: typeScale.caption, lineHeight: 18, fontFamily: Platform.OS === 'ios' ? 'Menlo' : 'monospace' },
  detailStateCard: { backgroundColor: colors.surface, padding: spacing.md, borderRadius: radius.card, gap: spacing.sm, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  detailStateNote: { color: colors.textSecondary, fontSize: typeScale.footnote, lineHeight: 19 },
  dataPanel: { backgroundColor: colors.surface, borderRadius: radius.card, paddingHorizontal: spacing.lg, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  detailField: { minHeight: 54, justifyContent: 'center', paddingVertical: spacing.sm, gap: 2 },
  detailFieldLabel: { color: colors.textSecondary, fontSize: typeScale.caption },
  detailFieldValue: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '500' },
  detailFieldValueProminent: { fontSize: 18, fontWeight: '700' },
  emptyInfraction: { backgroundColor: colors.surface, padding: spacing.lg, borderRadius: radius.card, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  emptyInfractionTitle: { color: colors.textPrimary, fontSize: typeScale.body, fontWeight: '600' },
  emptyInfractionCopy: { color: colors.textSecondary, fontSize: typeScale.footnote, lineHeight: 19, marginTop: spacing.xs },
  notePreview: { backgroundColor: colors.surface, borderRadius: radius.card, padding: spacing.md, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  notePreviewLabel: { color: colors.textSecondary, fontSize: typeScale.caption, fontWeight: '500' },
  notePreviewText: { color: colors.textPrimary, fontSize: typeScale.body, lineHeight: 21, marginTop: spacing.xs },
});
