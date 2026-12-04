export type SubjectQrType = 'driver' | 'vehicle';
const BASE64URL_ALPHABET = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_';

function decodeBase64Url(value: string): Uint8Array {
  const normalized = value.replace(/=+$/, '');
  const bytes: number[] = [];
  let buffer = 0;
  let bits = 0;
  for (const character of normalized) {
    const digit = BASE64URL_ALPHABET.indexOf(character);
    if (digit < 0) throw new Error('Invalid base64url');
    buffer = (buffer << 6) | digit;
    bits += 6;
    if (bits >= 8) {
      bits -= 8;
      bytes.push((buffer >> bits) & 0xff);
    }
  }
  return new Uint8Array(bytes);
}

export function getSignedQrSubjectType(token: string): SubjectQrType | null {
  const parts = token.trim().split('.');
  if (parts.length !== 3 || parts[0] !== 'v1') return null;
  try {
    const encodedJson = Array.from(decodeBase64Url(parts[1]))
      .map((byte) => `%${byte.toString(16).padStart(2, '0')}`)
      .join('');
    const payload = JSON.parse(decodeURIComponent(encodedJson)) as { typ?: unknown };
    return payload.typ === 'DRIVER' ? 'driver' : payload.typ === 'VEHICLE' ? 'vehicle' : null;
  } catch {
    return null;
  }
}

function canonicalType(value: string | undefined): SubjectQrType | null {
  const type = value?.toLowerCase().replace(/s$/, '');
  return type === 'driver' || type === 'vehicle' ? type : null;
}

function decodeSegment(value: string | undefined): string | null {
  if (!value) return null;
  try {
    return decodeURIComponent(value);
  } catch {
    return null;
  }
}

export function extractSignedQrToken(value: string, expectedType: SubjectQrType): string {
  const raw = value.trim();
  if (/^v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(raw)) return raw;

  // Avoid relying on URL being polyfilled in every Expo Go / Hermes version.
  const path = raw
    .replace(/^[a-z][a-z\d+.-]*:\/\/[^/?#]*/i, '')
    .split(/[?#]/, 1)[0];
  const parts = path.split('/').filter(Boolean).map(decodeSegment);
  if (parts.some((part) => part === null)) return raw;
  const segments = parts as string[];

  for (let index = 0; index < segments.length; index += 1) {
    const routeType = canonicalType(segments[index + 1]);
    if (segments[index] === 'verifier' && routeType === expectedType) {
      const candidate = segments[index + 2];
      if (candidate && /^v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(candidate)) return candidate;
    }

    if (
      segments[index] === 'public' &&
      segments[index + 1] === 'qr' &&
      canonicalType(segments[index + 2]) === expectedType
    ) {
      const candidate = segments[index + 3];
      if (candidate && /^v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(candidate)) return candidate;
    }
  }

  // Some official QR labels carry the signed token directly after the domain.
  const directToken = segments.find((part) => /^v1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/.test(part));
  if (directToken) return directToken;

  return raw;
}
