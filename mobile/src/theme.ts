import { DynamicColorIOS, Platform } from 'react-native';

const adaptiveColor = (light: string, dark: string) =>
  Platform.OS === 'ios' ? DynamicColorIOS({ light, dark }) : light;

export const colors = {
  primary: adaptiveColor('#176B57', '#80C8AE'),
  primaryDark: adaptiveColor('#105343', '#B2DCCD'),
  primaryLight: adaptiveColor('#E6F3EE', '#1D352E'),
  background: adaptiveColor('#F7F8FA', '#101513'),
  surface: adaptiveColor('#FFFFFF', '#1A211F'),
  textPrimary: adaptiveColor('#18211F', '#F3F5F4'),
  textSecondary: adaptiveColor('#697571', '#A5B0AB'),
  border: adaptiveColor('#E5EAE7', '#343D39'),
  success: adaptiveColor('#25845A', '#63C28B'),
  successLight: adaptiveColor('#E8F4ED', '#20372B'),
  warning: adaptiveColor('#D69B36', '#E2B75D'),
  warningText: adaptiveColor('#76500B', '#E2B75D'),
  warningLight: adaptiveColor('#FBF2DF', '#392F1C'),
  error: adaptiveColor('#C94C4C', '#F08080'),
  errorLight: adaptiveColor('#FCEDEC', '#3A2424'),
};

export const spacing = { xs: 4, sm: 8, md: 12, lg: 16, xl: 20, xxl: 24, xxxl: 32 } as const;
export const radius = { control: 10, card: 14, panel: 18, round: 999 } as const;
export const typeScale = { caption: 12, footnote: 13, body: 15, title: 22, largeTitle: 32 } as const;
