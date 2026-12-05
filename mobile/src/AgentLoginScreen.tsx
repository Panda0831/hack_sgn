import { useRef, useState } from 'react';
import {
  Image,
  KeyboardAvoidingView,
  Platform,
  Pressable,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  View,
  type TextInputInstance,
} from 'react-native';
import { colors, radius, spacing, typeScale } from './theme';

type Props = {
  configured: boolean;
  error: string | null;
  bottomInset: number;
  onSubmit: (email: string, password: string) => Promise<void>;
};

export function AgentLoginScreen({ configured, error, bottomInset, onSubmit }: Props) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [validationError, setValidationError] = useState<string | null>(null);
  const passwordInput = useRef<TextInputInstance | null>(null);

  async function submit() {
    setValidationError(null);
    const normalizedEmail = email.trim();
    if (!normalizedEmail || !password) {
      setValidationError('Saisissez votre e-mail et votre mot de passe.');
      return;
    }

    setIsSubmitting(true);
    try {
      await onSubmit(normalizedEmail, password);
    } finally {
      setIsSubmitting(false);
    }
  }

  const currentError = validationError ?? error;

  return (
    <KeyboardAvoidingView
      style={styles.keyboardArea}
      behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
    >
      <ScrollView contentContainerStyle={[styles.content, { paddingBottom: Math.max(spacing.xxxl, bottomInset + spacing.lg) }]} keyboardShouldPersistTaps="handled">
        <View style={styles.brand}>
          <Image source={require('../assets/logo.jpg')} style={styles.logo} accessibilityLabel="Logo Mobi’501" />
          <Text style={styles.brandName}>Mobi’501</Text>
          <Text style={styles.title}>Connexion agent</Text>
          <Text style={styles.subtitle}>Connectez-vous avec votre compte professionnel.</Text>
        </View>

        <View style={styles.form}>
          <Text style={styles.fieldLabel}>E-mail professionnel</Text>
          <TextInput
            style={styles.input}
            value={email}
            onChangeText={setEmail}
            placeholder="nom@organisation.mg"
            placeholderTextColor={colors.textSecondary}
            keyboardType="email-address"
            autoCapitalize="none"
            autoCorrect={false}
            textContentType="username"
            autoComplete="email"
            returnKeyType="next"
            onSubmitEditing={() => passwordInput.current?.focus()}
            accessibilityLabel="E-mail professionnel"
          />

          <Text style={styles.fieldLabel}>Mot de passe</Text>
          <TextInput
            ref={passwordInput}
            style={styles.input}
            value={password}
            onChangeText={setPassword}
            placeholder="Mot de passe"
            placeholderTextColor={colors.textSecondary}
            secureTextEntry
            textContentType="password"
            autoComplete="password"
            returnKeyType="go"
            onSubmitEditing={() => void submit()}
            accessibilityLabel="Mot de passe"
          />

          {currentError ? (
            <View style={styles.errorBox} accessibilityLiveRegion="polite">
              <Text style={styles.errorText}>{currentError}</Text>
            </View>
          ) : null}

          {!configured ? (
            <View style={styles.configBox}>
              <Text style={styles.configText}>
                Configure EXPO_PUBLIC_API_URL dans mobile/.env pour connecter le backend.
              </Text>
            </View>
          ) : null}

          <Pressable
            style={({ pressed }) => [styles.button, pressed && styles.pressed, (!configured || isSubmitting) && styles.disabled]}
            onPress={() => void submit()}
            disabled={!configured || isSubmitting}
            accessibilityRole="button"
            accessibilityState={{ disabled: !configured || isSubmitting, busy: isSubmitting }}
          >
            <Text style={styles.buttonText}>{isSubmitting ? 'Connexion…' : 'Se connecter'}</Text>
          </Pressable>
        </View>

        <Text style={styles.footer}>Votre session est conservée de manière sécurisée sur cet appareil.</Text>
      </ScrollView>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  keyboardArea: { flex: 1, backgroundColor: colors.background },
  content: { width: '100%', maxWidth: 520, alignSelf: 'center', flexGrow: 1, justifyContent: 'center', paddingHorizontal: spacing.xl, paddingTop: spacing.xxxl, gap: spacing.xxl },
  brand: { alignItems: 'flex-start', gap: spacing.sm, paddingHorizontal: 3 },
  logo: { width: 70, height: 70, borderRadius: 19, marginBottom: 9 },
  brandName: { color: colors.primary, fontSize: typeScale.body, fontWeight: '600' },
  title: { color: colors.textPrimary, fontSize: typeScale.largeTitle, lineHeight: 38, fontWeight: '700', letterSpacing: -0.5, marginTop: 2 },
  subtitle: { color: colors.textSecondary, fontSize: typeScale.body, lineHeight: 21, maxWidth: 330, marginTop: 1 },
  form: { gap: spacing.sm + 2, padding: spacing.lg, borderRadius: radius.panel, backgroundColor: colors.surface, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border },
  fieldLabel: { color: colors.textPrimary, fontSize: typeScale.footnote, fontWeight: '600', marginTop: 5 },
  input: { minHeight: 56, borderRadius: radius.control, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border, backgroundColor: colors.background, color: colors.textPrimary, paddingHorizontal: spacing.md, fontSize: typeScale.body },
  button: { minHeight: 56, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', borderRadius: radius.control, backgroundColor: colors.primary, marginTop: 9, paddingHorizontal: spacing.lg },
  buttonText: { color: colors.onPrimary, fontSize: 16, fontWeight: '700' },
  pressed: { opacity: 0.82 },
  disabled: { opacity: 0.48 },
  errorBox: { backgroundColor: colors.errorLight, borderRadius: radius.control, padding: spacing.md, marginTop: spacing.xs },
  errorText: { color: colors.error, fontSize: typeScale.footnote, lineHeight: 19 },
  configBox: { backgroundColor: colors.primaryLight, borderRadius: radius.control, padding: spacing.md },
  configText: { color: colors.textSecondary, fontSize: typeScale.footnote, lineHeight: 18 },
  footer: { color: colors.textSecondary, fontSize: typeScale.caption, lineHeight: 17, textAlign: 'center', paddingHorizontal: spacing.sm },
});
