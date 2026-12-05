import { DynamicColorIOS, Platform } from 'react-native';

const adaptiveColor = (light: string, dark: string) =>
  Platform.OS === 'ios' ? DynamicColorIOS({ light, dark }) : light;

export const colors = {
  // Mobi’501 field palette: warm paper, deep forest ink and one visible amber signal.
  primary: adaptiveColor('#0F5B4D', '#84D8B7'),
  primaryDark: adaptiveColor('#083F35', '#B3E9D1'),
  onPrimary: adaptiveColor('#FFFFFF', '#092B22'),
  primaryLight: adaptiveColor('#DCEFE7', '#1D3A31'),
  background: adaptiveColor('#F4F1E9', '#0E1714'),
  surface: adaptiveColor('#FFFCF5', '#17231E'),
  surfaceRaised: adaptiveColor('#FFFFFF', '#1C2B25'),
  textPrimary: adaptiveColor('#14231E', '#F2F5F1'),
  textSecondary: adaptiveColor('#63736A', '#AAB9B1'),
  border: adaptiveColor('#DDE2D8', '#33463D'),
  success: adaptiveColor('#1D8058', '#6DD09C'),
  successLight: adaptiveColor('#E3F2E8', '#1D392C'),
  warning: adaptiveColor('#D9932E', '#F2C56D'),
  warningText: adaptiveColor('#76500B', '#F2C56D'),
  warningLight: adaptiveColor('#FFF0D2', '#3B301E'),
  error: adaptiveColor('#C84E4E', '#F08A8A'),
  errorLight: adaptiveColor('#FBE8E5', '#3A2524'),
  accent: adaptiveColor('#F2B544', '#F2C56D'),
  accentInk: adaptiveColor('#4B3306', '#2F2106'),
};

export const spacing = { xs: 4, sm: 8, md: 12, lg: 16, xl: 20, xxl: 24, xxxl: 32, huge: 40 } as const;
export const radius = { control: 14, card: 18, panel: 24, round: 999 } as const;
export const typeScale = { caption: 12, footnote: 14, body: 16, title: 24, largeTitle: 34, display: 40 } as const;
