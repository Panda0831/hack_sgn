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
  const [emailTouched, setEmailTouched] = useState(false);
  const [passwordTouched, setPasswordTouched] = useState(false);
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
          <View style={styles.brandTopline}>
            <View style={styles.logoFrame}>
              <Image source={require('../assets/logo.jpg')} style={styles.logo} accessibilityLabel="Logo Mobi’501" />
            </View>
            <Text style={styles.brandKicker}>POSTE TERRAIN</Text>
          </View>
          <Text style={styles.brandName}>Mobi’501</Text>
          <Text style={styles.title}>Connexion agent</Text>
          <Text style={styles.subtitle}>Accédez à votre poste de contrôle et vérifiez les titres en quelques secondes.</Text>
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
            onBlur={() => setEmailTouched(true)}
            onSubmitEditing={() => passwordInput.current?.focus()}
            accessibilityLabel="E-mail professionnel"
          />
          {emailTouched && !email.trim() ? <Text style={styles.fieldError}>L’e-mail professionnel est requis.</Text> : null}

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
            onBlur={() => setPasswordTouched(true)}
            onSubmitEditing={() => void submit()}
            accessibilityLabel="Mot de passe"
          />
          {passwordTouched && !password ? <Text style={styles.fieldError}>Le mot de passe est requis.</Text> : null}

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
  brandTopline: { flexDirection: 'row', alignItems: 'center', gap: spacing.md, marginBottom: spacing.sm },
  logoFrame: { width: 72, height: 72, borderRadius: 23, alignItems: 'center', justifyContent: 'center', backgroundColor: colors.accent, transform: [{ rotate: '-4deg' }] },
  logo: { width: 60, height: 60, borderRadius: 18, transform: [{ rotate: '4deg' }] },
  brandKicker: { color: colors.primary, fontSize: 11, fontWeight: '800', letterSpacing: 1.1 },
  brandName: { color: colors.primary, fontSize: typeScale.body, fontWeight: '800', letterSpacing: 0.2 },
  title: { color: colors.textPrimary, fontSize: typeScale.largeTitle, lineHeight: 40, fontWeight: '800', letterSpacing: -0.8, marginTop: 2 },
  subtitle: { color: colors.textSecondary, fontSize: typeScale.body, lineHeight: 23, maxWidth: 350, marginTop: 1 },
  form: { gap: spacing.sm + 2, padding: spacing.xl, borderRadius: radius.panel, backgroundColor: colors.surfaceRaised, borderWidth: StyleSheet.hairlineWidth, borderColor: colors.border, shadowColor: '#1D2B25', shadowOpacity: 0.08, shadowRadius: 18, shadowOffset: { width: 0, height: 10 }, elevation: 3 },
  fieldLabel: { color: colors.textPrimary, fontSize: typeScale.footnote, fontWeight: '800', marginTop: 5 },
  input: { minHeight: 58, borderRadius: radius.control, borderWidth: 1, borderColor: colors.border, backgroundColor: colors.background, color: colors.textPrimary, paddingHorizontal: spacing.md, fontSize: typeScale.body },
  fieldError: { color: colors.error, fontSize: typeScale.caption, marginTop: -spacing.xs },
  button: { minHeight: 58, flexDirection: 'row', alignItems: 'center', justifyContent: 'center', borderRadius: 16, backgroundColor: colors.primary, marginTop: 9, paddingHorizontal: spacing.lg, shadowColor: '#0B392E', shadowOpacity: 0.16, shadowRadius: 10, shadowOffset: { width: 0, height: 5 }, elevation: 3 },
  buttonText: { color: colors.onPrimary, fontSize: typeScale.body, fontWeight: '800' },
  pressed: { opacity: 0.82, transform: [{ scale: 0.985 }] },
  disabled: { opacity: 0.48 },
  errorBox: { backgroundColor: colors.errorLight, borderRadius: radius.control, padding: spacing.md, marginTop: spacing.xs, borderWidth: 1, borderColor: colors.error },
  errorText: { color: colors.error, fontSize: typeScale.footnote, lineHeight: 19, fontWeight: '600' },
  configBox: { backgroundColor: colors.primaryLight, borderRadius: radius.control, padding: spacing.md },
  configText: { color: colors.textSecondary, fontSize: typeScale.footnote, lineHeight: 18 },
  footer: { color: colors.textSecondary, fontSize: typeScale.caption, lineHeight: 17, textAlign: 'center', paddingHorizontal: spacing.sm },
});
