import { useEffect, useMemo, useState } from 'react';
import { Ionicons } from '@expo/vector-icons';
import {
  Image,
  Platform,
  Pressable,
  StyleSheet,
  Text,
  useColorScheme,
  View,
} from 'react-native';
import {
  Driver,
  ScanVerification,
  Vehicle,
  VerificationVerdict,
} from './domain';
import type { FraudAnalysis } from './policeService';
import { mockVerificationByVerdict } from './mockData';
import { colors, radius, spacing, typeScale } from './theme';

type Props = {
  vehicle: Vehicle;
  driver: Driver;
  verification?: ScanVerification;
  fraudAnalysis?: FraudAnalysis;
  onContinue: () => void;
  onRescan?: () => void;
  onReport?: () => void;
};

type Tone = 'success' | 'error' | 'warning';

const REASON_LABELS: Record<string, { title: string; detail: string }> = {
  INVALID_TOKEN: {
    title: 'QR illisible ou corrompu',
    detail: 'Le jeton scanné ne respecte pas le format officiel Mobi’501.',
  },
  INVALID_SIGNATURE: {
    title: 'Signature cryptographique invalide',
    detail: 'L’authenticité de ce QR code n’a pas pu être confirmée.',
  },
  UNKNOWN_KEY: {
    title: 'Clé de signature inconnue',
    detail: 'Synchronisez les clés publiques depuis le serveur.',
  },
  WRONG_SUBJECT_TYPE: {
    title: 'Type de QR inversé',
    detail: 'Un QR véhicule a été présenté à la place du conducteur, ou inversement.',
  },
  UNKNOWN_QR: {
    title: 'QR inconnu du registre',
    detail: 'Ce QR code n’est rattaché à aucun titre enregistré.',
  },
  REVOKED_QR: {
    title: 'QR révoqué',
    detail: 'Ce titre a été invalidé par l’autorité municipale.',
  },
  VEHICLE_INACTIVE: {
    title: 'Véhicule suspendu ou inactif',
    detail: 'Le véhicule n’est pas autorisé à circuler actuellement.',
  },
  DRIVER_INACTIVE: {
    title: 'Conducteur suspendu ou inactif',
    detail: 'La carte professionnelle du conducteur n’est pas active.',
  },
  DRIVER_NOT_COMPLIANT: {
    title: 'Dossier chauffeur non conforme',
    detail: 'Une pièce obligatoire du chauffeur est manquante, en attente, rejetée ou expirée.',
  },
  COMPLIANCE_UNKNOWN: {
    title: 'Conformité véhicule à vérifier',
    detail: 'Les documents réglementaires n’ont pas pu être confirmés.',
  },
  VEHICLE_NOT_COMPLIANT: {
    title: 'Dossier véhicule non conforme',
    detail: 'Au moins une pièce obligatoire est expirée ou manquante.',
  },
  NO_ACTIVE_ASSIGNMENT: {
    title: 'Association à vérifier',
    detail: 'Aucune affectation active entre ce chauffeur et ce véhicule à l’heure du contrôle.',
  },
  RECORD_NOT_FOUND: {
    title: 'Fiche absente du cache local',
    detail: 'Synchronisez les données ou vérifiez en ligne.',
  },
};

const QR_ERROR_CODES = new Set([
  'INVALID_TOKEN',
  'INVALID_SIGNATURE',
  'UNKNOWN_KEY',
  'WRONG_SUBJECT_TYPE',
  'UNKNOWN_QR',
  'REVOKED_QR',
]);

const VEHICLE_ERROR_CODES = new Set(['VEHICLE_INACTIVE', 'VEHICLE_NOT_COMPLIANT']);
const LEGACY_ASSIGNMENT_ERROR_CODES = new Set([
  'NO_ASSIGNMENT',
  'ASSIGNMENT_EXPIRED',
  'ASSIGNMENT_NOT_STARTED',
  'ASSIGNMENT_INVALID',
]);

function formatHour(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return 'à l’instant';
  return date.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return 'CD';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function resolveTonePalette(tone: Tone, isDark: boolean) {
  if (tone === 'success') {
    return {
      bg: colors.successLight,
      accent: colors.success,
      text: colors.success,
      iconHex: isDark ? '#63C28B' : '#25845A',
    };
  }
  if (tone === 'error') {
    return {
      bg: colors.errorLight,
      accent: colors.error,
      text: colors.error,
      iconHex: isDark ? '#F08080' : '#C94C4C',
    };
  }
  return {
    bg: colors.warningLight,
    accent: colors.warning,
    text: colors.warningText,
    iconHex: isDark ? '#E2B75D' : '#76500B',
  };
}

export function ScanResultScreen({
  vehicle,
  driver,
  verification,
  fraudAnalysis,
  onContinue,
  onRescan,
  onReport,
}: Props) {
  const isDark = useColorScheme() === 'dark';
  const isDemo = !verification || verification.source === 'demo';
  const [demoVerdict, setDemoVerdict] = useState<VerificationVerdict>(
    verification?.result ?? 'COMPLIANT',
  );

  useEffect(() => {
    if (verification?.result) {
      setDemoVerdict(verification.result);
    }
  }, [verification?.result]);

  const activeVerification = useMemo<ScanVerification>(() => {
    if (verification && verification.source !== 'demo') return verification;
    return mockVerificationByVerdict[demoVerdict];
  }, [demoVerdict, verification]);

  const verdictMeta = useMemo(() => {
    if (activeVerification.result === 'COMPLIANT') {
      return {
        tone: 'success' as Tone,
        icon: 'shield-checkmark' as const,
        eyebrow: 'Contrôle conforme',
        title: 'Circulation autorisée',
        subtitle: 'QR codes authentiques, pièces à jour et conducteur associé.',
      };
    }
    if (activeVerification.result === 'NON_COMPLIANT') {
      return {
        tone: 'error' as Tone,
        icon: 'alert-circle' as const,
        eyebrow: 'Anomalie détectée',
        title: 'Non conforme',
        subtitle: 'Vérifiez les motifs ci-dessous avant d’enregistrer votre constat.',
      };
    }
    return {
      tone: 'warning' as Tone,
      icon: 'help-circle' as const,
      eyebrow: 'Contrôle incomplet',
      title: 'À vérifier',
      subtitle: 'Impossible de confirmer la conformité complète depuis ce poste.',
    };
  }, [activeVerification.result]);

  const verdictPalette = resolveTonePalette(verdictMeta.tone, isDark);
  const visibleReasonCodes = activeVerification.reasonCodes.filter(
    (code) => !LEGACY_ASSIGNMENT_ERROR_CODES.has(code),
  );

  const checklist = useMemo(() => {
    const reasons = new Set(
      activeVerification.reasonCodes.filter((code) => !LEGACY_ASSIGNMENT_ERROR_CODES.has(code)),
    );
    const hasQrIssue = [...reasons].some((code) => QR_ERROR_CODES.has(code));
    const hasVehicleIssue = [...reasons].some((code) => VEHICLE_ERROR_CODES.has(code));
    const hasDriverIssue = reasons.has('DRIVER_INACTIVE') || reasons.has('DRIVER_NOT_COMPLIANT');
    const hasAssociationIssue =
      reasons.has('NO_ACTIVE_ASSIGNMENT')
      || [...LEGACY_ASSIGNMENT_ERROR_CODES].some((code) => reasons.has(code));

    const qrCheck: { label: string; value: string; tone: Tone } = hasQrIssue
      ? { label: 'Authenticité QR', value: reasons.has('REVOKED_QR') ? 'Révoqué' : 'Invalide', tone: 'error' }
      : activeVerification.source === 'demo' && activeVerification.result === 'UNKNOWN'
        ? { label: 'Authenticité QR', value: 'Non vérifiée', tone: 'warning' }
        : { label: 'Authenticité QR', value: 'Signés et actifs', tone: 'success' };

    const vehicleCheck: { label: string; value: string; tone: Tone } = hasVehicleIssue
      ? { label: 'Dossier véhicule', value: 'Non conforme', tone: 'error' }
      : reasons.has('COMPLIANCE_UNKNOWN') || activeVerification.result === 'UNKNOWN'
        ? { label: 'Dossier véhicule', value: 'À vérifier', tone: 'warning' }
        : { label: 'Dossier véhicule', value: 'À jour', tone: 'success' };

    const driverCheck: { label: string; value: string; tone: Tone } = hasDriverIssue
      ? { label: 'Dossier chauffeur', value: 'Non conforme', tone: 'error' }
      : { label: 'Dossier chauffeur', value: 'À jour', tone: 'success' };

    const associationCheck: { label: string; value: string; tone: Tone } = hasAssociationIssue
      ? { label: 'Association', value: 'À vérifier', tone: 'error' }
      : { label: 'Association', value: 'Active', tone: 'success' };

    return [qrCheck, vehicleCheck, driverCheck, associationCheck];
  }, [activeVerification]);

  const sourceLabel = useMemo(() => {
    if (activeVerification.source === 'server') {
      return `Vérifié en ligne · ${formatHour(activeVerification.checkedAt)}`;
    }
    if (activeVerification.source === 'offline_cache') {
      const syncTime = activeVerification.lastSyncAt ? formatHour(activeVerification.lastSyncAt) : 'inconnue';
      return activeVerification.cacheStale
        ? `Cache hors ligne ancien (> 24 h) · Synchro ${syncTime}`
        : `Cache hors ligne · Synchro ${syncTime}`;
    }
    return 'Aperçu démonstration · En attente du socle QR/Registre';
  }, [activeVerification]);

  const secondaryIconHex = isDark ? '#AAB9B1' : '#63736A';
  const primaryHex = isDark ? '#84D8B7' : '#0F5B4D';
  const errorHex = isDark ? '#F08A8A' : '#C84E4E';

  return (
    <View style={styles.container}>
      {onRescan ? (
        <Pressable
          style={({ pressed }) => [styles.backButton, pressed && styles.navPressed]}
          onPress={onRescan}
          accessibilityRole="button"
          accessibilityLabel="Revenir au scanner pour scanner à nouveau"
          hitSlop={8}
        >
          <Ionicons name="chevron-back" size={20} color={primaryHex} />
          <Text style={styles.backText}>Nouveau scan</Text>
        </Pressable>
      ) : null}

      <View style={styles.headerBlock}>
        <Text style={styles.pageEyebrow}>Résultat du double scan</Text>
        <Text style={styles.pageTitle}>Fiche de contrôle</Text>
      </View>

      {isDemo ? (
        <View style={styles.demoSwitcherCard}>
          <Text style={styles.demoSwitcherLabel}>Simulation du verdict (socle en cours)</Text>
          <View style={styles.demoSegments} accessibilityRole="tablist">
            {(
              [
                { key: 'COMPLIANT', label: 'Conforme' },
                { key: 'NON_COMPLIANT', label: 'Non conforme' },
                { key: 'UNKNOWN', label: 'À vérifier' },
              ] as const
            ).map((item) => {
              const selected = demoVerdict === item.key;
              return (
                <Pressable
                  key={item.key}
                  style={({ pressed }) => [
                    styles.demoSegment,
                    selected && styles.demoSegmentActive,
                    pressed && styles.pressed,
                  ]}
                  onPress={() => setDemoVerdict(item.key)}
                  hitSlop={4}
                  accessibilityRole="tab"
                  accessibilityState={{ selected }}
                  accessibilityLabel={`Prévisualiser l'état ${item.label}`}
                >
                  <Text
                    style={[
                      styles.demoSegmentText,
                      selected && styles.demoSegmentTextActive,
                    ]}
                  >
                    {item.label}
                  </Text>
                </Pressable>
              );
            })}
          </View>
        </View>
      ) : null}

      <View
        style={[
          styles.verdictCard,
          { backgroundColor: verdictPalette.bg, borderColor: verdictPalette.accent },
        ]}
        accessibilityLiveRegion="polite"
      >
        <View style={styles.verdictTop}>
          <View style={[styles.verdictIconBadge, { backgroundColor: colors.surface }]}>
            <Ionicons name={verdictMeta.icon} size={26} color={verdictPalette.iconHex} />
          </View>
          <View style={styles.verdictCopy}>
            <Text style={[styles.verdictEyebrow, { color: verdictPalette.text }]}>
              {verdictMeta.eyebrow}
            </Text>
            <Text style={styles.verdictTitle}>{verdictMeta.title}</Text>
          </View>
        </View>
        <Text style={styles.verdictSubtitle}>{verdictMeta.subtitle}</Text>
        <View style={styles.sourceStrip}>
          <Ionicons
            name={
              activeVerification.source === 'server'
                ? 'cloud-done-outline'
                : activeVerification.source === 'offline_cache'
                  ? 'hardware-chip-outline'
                  : 'flask-outline'
            }
            size={14}
            color={secondaryIconHex}
          />
          <Text style={styles.sourceText}>{sourceLabel}</Text>
        </View>
      </View>

      <Text style={styles.sectionTitle}>Points vérifiés</Text>
      <View style={styles.groupedCard}>
        {checklist.map((item, index) => {
          const palette = resolveTonePalette(item.tone, isDark);
          return (
            <View key={item.label}>
              {index > 0 ? <View style={styles.divider} /> : null}
              <View style={styles.checkRow}>
                <Text style={styles.checkLabel}>{item.label}</Text>
                <View style={[styles.pill, { backgroundColor: palette.bg }]}>
                  <View style={[styles.pillDot, { backgroundColor: palette.accent }]} />
                  <Text style={[styles.pillText, { color: palette.text }]}>{item.value}</Text>
                </View>
              </View>
            </View>
          );
        })}
      </View>

      {visibleReasonCodes.length > 0 ? (
        <>
          <Text style={styles.sectionTitle}>Motifs signalés</Text>
          <View style={styles.groupedCard}>
            {visibleReasonCodes.map((code, index) => {
              const mapped = REASON_LABELS[code] ?? {
                title: code,
                detail: 'Vérifiez ce point auprès du registre municipal.',
              };
              return (
                <View key={code}>
                  {index > 0 ? <View style={styles.divider} /> : null}
                  <View style={styles.reasonRow}>
                    <Ionicons
                      name="information-circle-outline"
                      size={18}
                      color={verdictPalette.iconHex}
                      style={styles.reasonIcon}
                    />
                    <View style={styles.reasonCopy}>
                      <Text style={styles.reasonTitle}>{mapped.title}</Text>
                      <Text style={styles.reasonDetail}>{mapped.detail}</Text>
                    </View>
                  </View>
                </View>
              );
            })}
          </View>
        </>
      ) : null}

      {fraudAnalysis ? (
        <>
          <Text style={styles.sectionTitle}>Analyse MobiFraud</Text>
          <View style={styles.fraudCard} accessibilityLiveRegion="polite">
            <View style={styles.fraudHeader}>
              <Text style={styles.fraudPriorityLabel}>Priorité indicative</Text>
              <Text
                style={[
                  styles.fraudPriority,
                  {
                    color:
                      fraudAnalysis.severity === 'HIGH' || fraudAnalysis.severity === 'CRITICAL'
                        ? colors.error
                        : fraudAnalysis.severity === 'MEDIUM'
                          ? colors.warningText
                          : colors.success,
                  },
                ]}
              >
                {fraudSeverityLabel(fraudAnalysis.severity)}
              </Text>
            </View>
            {fraudAnalysis.answer ? (
              <Text style={styles.reasonDetail}>{fraudAnalysis.answer}</Text>
            ) : null}
            {fraudAnalysis.findings.length > 0 ? (
              fraudAnalysis.findings.map((finding) => (
                <View key={finding.code} style={styles.fraudFinding}>
                  <Text style={styles.reasonTitle}>{finding.title}</Text>
                  <Text style={styles.reasonDetail}>{finding.detail}</Text>
                </View>
              ))
            ) : (
              <Text style={styles.reasonDetail}>
                {fraudAnalysis.status === 'SUCCEEDED'
                  ? 'Aucun indice suspect n’a été détecté dans les données disponibles.'
                  : 'Aucun indice n’est disponible pour le moment.'}
              </Text>
            )}
            <Text style={styles.fraudDisclaimer}>
              Une alerte est une piste à vérifier, jamais une preuve de fraude.
            </Text>
          </View>
        </>
      ) : null}

      <Text style={styles.sectionTitle}>Véhicule contrôlé</Text>
      <View style={styles.entityCard}>
        <View style={styles.vehicleHeader}>
          <View style={styles.plateBadge}>
            <Text style={styles.plateText} selectable>
              {vehicle.plate}
            </Text>
          </View>
          <View style={styles.vehicleHeaderMeta}>
            <Text style={styles.entityTitle}>
              {vehicle.type} · {vehicle.color}
            </Text>
            <Text style={styles.entitySubtitle} selectable>
              Code {vehicle.code}
            </Text>
          </View>
          <View
            style={[
              styles.statusChip,
              {
                backgroundColor:
                  vehicle.status === 'SUSPENDED' ? colors.errorLight : colors.successLight,
              },
            ]}
          >
            <Text
              style={[
                styles.statusChipText,
                {
                  color:
                    vehicle.status === 'SUSPENDED' ? colors.error : colors.success,
                },
              ]}
            >
              {vehicle.status === 'SUSPENDED' ? 'Suspendu' : 'Actif'}
            </Text>
          </View>
        </View>
        <View style={styles.divider} />
        <View style={styles.metaGrid}>
          <View style={styles.metaCell}>
            <Text style={styles.metaLabel}>Zone déclarée</Text>
            <Text style={styles.metaValue}>{vehicle.zone}</Text>
          </View>
          <View style={styles.metaCell}>
            <Text style={styles.metaLabel}>QR Véhicule</Text>
            <Text style={styles.metaValue}>{vehicle.qrToken ? 'Jeton signé' : 'Simulation'}</Text>
          </View>
        </View>
      </View>

      <Text style={styles.sectionTitle}>Conducteur présenté</Text>
      <View style={styles.entityCard}>
        <View style={styles.driverHeader}>
          {driver.photoUrl ? (
            <Image
              source={{ uri: driver.photoUrl }}
              style={styles.driverAvatarImage}
              accessibilityLabel={`Photo de ${driver.displayName}`}
            />
          ) : (
            <View
              style={styles.driverAvatarPlaceholder}
              accessibilityLabel={`Initiales ${getInitials(driver.displayName)}`}
            >
              <Text style={styles.driverAvatarInitials}>{getInitials(driver.displayName)}</Text>
            </View>
          )}
          <View style={styles.driverHeaderCopy}>
            <Text style={styles.entityTitle}>{driver.displayName}</Text>
            <Text style={styles.entitySubtitle} selectable>
              Carte · {driver.cardNumber}
            </Text>
          </View>
          <View
            style={[
              styles.statusChip,
              {
                backgroundColor:
                  driver.status === 'SUSPENDED' || driver.certificate === 'Suspendu'
                    ? colors.errorLight
                    : driver.certificate === 'À renouveler'
                      ? colors.warningLight
                      : colors.successLight,
              },
            ]}
          >
            <Text
              style={[
                styles.statusChipText,
                {
                  color:
                    driver.status === 'SUSPENDED' || driver.certificate === 'Suspendu'
                      ? colors.error
                      : driver.certificate === 'À renouveler'
                        ? colors.warningText
                        : colors.success,
                },
              ]}
            >
              {driver.certificate}
            </Text>
          </View>
        </View>
        <View style={styles.divider} />
        <View style={styles.metaGrid}>
          <View style={styles.metaCell}>
            <Text style={styles.metaLabel}>Contrôle visuel</Text>
            <Text style={styles.metaValue}>Comparer visage & carte</Text>
          </View>
          <View style={styles.metaCell}>
            <Text style={styles.metaLabel}>QR Conducteur</Text>
            <Text style={styles.metaValue}>{driver.qrToken ? 'Jeton signé' : 'Simulation'}</Text>
          </View>
        </View>
      </View>

      <View style={styles.actionsBlock}>
        <Pressable
          style={({ pressed }) => [styles.primaryButton, pressed && styles.pressed]}
          onPress={onContinue}
          accessibilityRole="button"
          accessibilityLabel="Saisir le constat de contrôle"
        >
          <Ionicons name="clipboard-outline" size={20} color={isDark ? '#2F2106' : '#4B3306'} />
          <Text style={styles.primaryButtonText}>Saisir le contrôle</Text>
        </Pressable>

        {onReport ? (
          <Pressable
            style={({ pressed }) => [styles.reportButton, pressed && styles.pressed]}
            onPress={onReport}
            accessibilityRole="button"
            accessibilityLabel="Signaler une anomalie aux services municipaux"
          >
            <Ionicons name="flag-outline" size={18} color={errorHex} />
            <Text style={styles.reportButtonText}>Signaler une anomalie</Text>
          </Pressable>
        ) : null}
      </View>
    </View>
  );
}

function fraudSeverityLabel(severity: FraudAnalysis['severity']) {
  const labels: Record<FraudAnalysis['severity'], string> = {
    NONE: 'Aucun indice',
    LOW: 'Faible',
    MEDIUM: 'Modérée',
    HIGH: 'Élevée',
    CRITICAL: 'Très élevée',
  };
  return labels[severity];
}

const styles = StyleSheet.create({
  container: {
    gap: spacing.xl,
  },
  backButton: {
    minHeight: 44,
    flexDirection: 'row',
    alignItems: 'center',
    alignSelf: 'flex-start',
    gap: spacing.xs,
    paddingRight: spacing.md,
  },
  backText: {
    color: colors.primary,
    fontSize: typeScale.body,
    fontWeight: '500',
  },
  navPressed: {
    opacity: 0.72,
  },
  pressed: {
    opacity: 0.82,
  },
  headerBlock: {
    gap: 2,
  },
  pageEyebrow: {
    color: colors.primary,
    fontSize: 11,
    fontWeight: '800',
    letterSpacing: 1,
  },
  pageTitle: {
    color: colors.textPrimary,
    fontSize: 31,
    lineHeight: 37,
    fontWeight: '800',
    letterSpacing: -0.7,
  },
  demoSwitcherCard: {
    backgroundColor: colors.surfaceRaised,
    borderRadius: radius.panel,
    padding: spacing.sm,
    gap: spacing.xs,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
  },
  demoSwitcherLabel: {
    color: colors.textSecondary,
    fontSize: typeScale.caption,
    fontWeight: '500',
    paddingHorizontal: spacing.xs,
  },
  demoSegments: {
    flexDirection: 'row',
    gap: spacing.xs,
  },
  demoSegment: {
    flex: 1,
    minHeight: 44,
    borderRadius: radius.control,
    alignItems: 'center',
    justifyContent: 'center',
    backgroundColor: colors.background,
    paddingHorizontal: spacing.xs,
  },
  demoSegmentActive: {
    backgroundColor: colors.primary,
  },
  demoSegmentText: {
    color: colors.textSecondary,
    fontSize: typeScale.caption,
    fontWeight: '600',
  },
  demoSegmentTextActive: {
    color: '#FFFFFF',
  },
  verdictCard: {
    borderRadius: radius.panel,
    padding: spacing.lg,
    gap: spacing.sm,
    borderWidth: 1,
    shadowColor: '#1D2B25',
    shadowOpacity: 0.08,
    shadowRadius: 16,
    shadowOffset: { width: 0, height: 8 },
    elevation: 3,
  },
  verdictTop: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
  },
  verdictIconBadge: {
    width: 48,
    height: 48,
    borderRadius: radius.card,
    alignItems: 'center',
    justifyContent: 'center',
  },
  verdictCopy: {
    flex: 1,
    gap: 2,
  },
  verdictEyebrow: {
    fontSize: typeScale.caption,
    fontWeight: '700',
    textTransform: 'uppercase',
    letterSpacing: 0.4,
  },
  verdictTitle: {
    color: colors.textPrimary,
    fontSize: typeScale.title,
    lineHeight: 27,
    fontWeight: '700',
  },
  verdictSubtitle: {
    color: colors.textPrimary,
    fontSize: typeScale.footnote,
    lineHeight: 19,
  },
  sourceStrip: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    paddingTop: spacing.xs,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
  },
  sourceText: {
    flex: 1,
    color: colors.textSecondary,
    fontSize: typeScale.caption,
    fontWeight: '500',
  },
  sectionTitle: {
    color: colors.textPrimary,
    fontSize: 17,
    fontWeight: '600',
    marginTop: spacing.xs,
  },
  groupedCard: {
    backgroundColor: colors.surfaceRaised,
    borderRadius: radius.card,
    paddingHorizontal: spacing.lg,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
  },
  fraudCard: {
    backgroundColor: colors.surfaceRaised,
    borderRadius: radius.card,
    padding: spacing.lg,
    gap: spacing.sm,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
  },
  fraudHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    gap: spacing.md,
  },
  fraudPriorityLabel: {
    color: colors.textSecondary,
    fontSize: typeScale.footnote,
  },
  fraudPriority: {
    fontSize: typeScale.footnote,
    fontWeight: '700',
  },
  fraudFinding: {
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
    paddingTop: spacing.sm,
    gap: 2,
  },
  fraudDisclaimer: {
    color: colors.textSecondary,
    fontSize: typeScale.caption,
    lineHeight: 17,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: colors.border,
    paddingTop: spacing.sm,
  },
  divider: {
    height: StyleSheet.hairlineWidth,
    backgroundColor: colors.border,
  },
  checkRow: {
    minHeight: 50,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: spacing.md,
    paddingVertical: spacing.sm,
  },
  checkLabel: {
    flex: 1,
    color: colors.textPrimary,
    fontSize: typeScale.body,
    fontWeight: '500',
  },
  pill: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.xs,
    paddingHorizontal: spacing.sm,
    paddingVertical: 5,
    borderRadius: radius.round,
  },
  pillDot: {
    width: 7,
    height: 7,
    borderRadius: 4,
  },
  pillText: {
    fontSize: typeScale.caption,
    fontWeight: '600',
  },
  reasonRow: {
    flexDirection: 'row',
    alignItems: 'flex-start',
    gap: spacing.sm,
    paddingVertical: spacing.md,
  },
  reasonIcon: {
    marginTop: 2,
  },
  reasonCopy: {
    flex: 1,
    gap: 2,
  },
  reasonTitle: {
    color: colors.textPrimary,
    fontSize: typeScale.body,
    fontWeight: '600',
  },
  reasonDetail: {
    color: colors.textSecondary,
    fontSize: typeScale.footnote,
    lineHeight: 19,
  },
  entityCard: {
    backgroundColor: colors.surfaceRaised,
    borderRadius: radius.card,
    paddingHorizontal: spacing.lg,
    paddingVertical: spacing.md,
    gap: spacing.md,
    borderWidth: StyleSheet.hairlineWidth,
    borderColor: colors.border,
  },
  vehicleHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
  },
  plateBadge: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.sm,
    borderRadius: radius.control,
    backgroundColor: colors.primaryLight,
    borderWidth: 1,
    borderColor: colors.primary,
  },
  plateText: {
    color: colors.primaryDark,
    fontSize: 16,
    fontWeight: '700',
    letterSpacing: 0.6,
    fontFamily: Platform.OS === 'ios' ? 'Menlo' : 'monospace',
  },
  vehicleHeaderMeta: {
    flex: 1,
    gap: 2,
  },
  driverHeader: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.md,
  },
  driverAvatarImage: {
    width: 54,
    height: 54,
    borderRadius: 27,
    backgroundColor: colors.primaryLight,
  },
  driverAvatarPlaceholder: {
    width: 54,
    height: 54,
    borderRadius: 27,
    backgroundColor: colors.primaryLight,
    borderWidth: 1,
    borderColor: colors.primary,
    alignItems: 'center',
    justifyContent: 'center',
  },
  driverAvatarInitials: {
    color: colors.primaryDark,
    fontSize: 18,
    fontWeight: '700',
  },
  driverHeaderCopy: {
    flex: 1,
    gap: 2,
  },
  entityTitle: {
    color: colors.textPrimary,
    fontSize: typeScale.body,
    fontWeight: '700',
  },
  entitySubtitle: {
    color: colors.textSecondary,
    fontSize: typeScale.footnote,
  },
  statusChip: {
    paddingHorizontal: spacing.sm,
    paddingVertical: 5,
    borderRadius: radius.round,
  },
  statusChipText: {
    fontSize: typeScale.caption,
    fontWeight: '700',
  },
  metaGrid: {
    flexDirection: 'row',
    gap: spacing.md,
  },
  metaCell: {
    flex: 1,
    gap: 2,
  },
  metaLabel: {
    color: colors.textSecondary,
    fontSize: typeScale.caption,
  },
  metaValue: {
    color: colors.textPrimary,
    fontSize: typeScale.footnote,
    fontWeight: '600',
  },
  actionsBlock: {
    gap: spacing.sm,
    marginTop: spacing.xs,
  },
  primaryButton: {
    minHeight: 58,
    borderRadius: 16,
    backgroundColor: colors.accent,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.sm,
    paddingHorizontal: spacing.lg,
    shadowColor: '#301F02',
    shadowOpacity: 0.14,
    shadowRadius: 10,
    shadowOffset: { width: 0, height: 5 },
    elevation: 3,
  },
  primaryButtonText: {
    color: colors.accentInk,
    fontSize: typeScale.body,
    fontWeight: '600',
  },
  reportButton: {
    minHeight: 54,
    borderRadius: 16,
    borderWidth: 1,
    borderColor: colors.error,
    backgroundColor: colors.surface,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'center',
    gap: spacing.sm,
    paddingHorizontal: spacing.lg,
  },
  reportButtonText: {
    color: colors.error,
    fontSize: typeScale.body,
    fontWeight: '600',
  },
});
