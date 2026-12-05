import { DynamicColorIOS, Platform } from 'react-native';

const adaptiveColor = (light: string, dark: string) =>
  Platform.OS === 'ios' ? DynamicColorIOS({ light, dark }) : light;

export const colors = {
  primary: adaptiveColor('#17624F', '#8BCBB1'),
  primaryDark: adaptiveColor('#123F34', '#B1DECA'),
  onPrimary: adaptiveColor('#FFFFFF', '#17342A'),
  primaryLight: adaptiveColor('#E5F0E9', '#20372E'),
  background: adaptiveColor('#F6F7F4', '#111512'),
  surface: adaptiveColor('#FFFFFF', '#1A201C'),
  textPrimary: adaptiveColor('#17231E', '#F2F5F2'),
  textSecondary: adaptiveColor('#66736C', '#A5B0A9'),
  border: adaptiveColor('#E3E5DC', '#35413A'),
  success: adaptiveColor('#25845A', '#63C28B'),
  successLight: adaptiveColor('#E8F4ED', '#20372B'),
  warning: adaptiveColor('#D69B36', '#E2B75D'),
  warningText: adaptiveColor('#76500B', '#E2B75D'),
  warningLight: adaptiveColor('#FBF2DF', '#392F1C'),
  error: adaptiveColor('#C94C4C', '#F08080'),
  errorLight: adaptiveColor('#FCEDEC', '#3A2424'),
};

export const spacing = { xs: 4, sm: 8, md: 12, lg: 16, xl: 20, xxl: 24, xxxl: 32 } as const;
export const radius = { control: 10, card: 12, panel: 16, round: 999 } as const;
export const typeScale = { caption: 12, footnote: 13, body: 15, title: 22, largeTitle: 32 } as const;
