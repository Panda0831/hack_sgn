import { useEffect, useRef } from 'react';
import { Animated, Easing, StyleSheet, Text, View, useWindowDimensions } from 'react-native';

type TukTukRideProps = {
  mode: 'loading' | 'transition';
  label?: string;
  reduceMotion: boolean;
  onFinished?: () => void;
};

export function TukTukRide({ mode, label, reduceMotion, onFinished }: TukTukRideProps) {
  const { width: windowWidth } = useWindowDimensions();
  const progress = useRef(new Animated.Value(0)).current;
  const wheelSpin = useRef(new Animated.Value(0)).current;
  const trackWidth = Math.max(160, windowWidth - 80);
  const travel = Math.max(90, trackWidth - 54);
  const x = progress.interpolate({ inputRange: [0, 1], outputRange: [0, travel] });
  const rotation = wheelSpin.interpolate({ inputRange: [0, 1], outputRange: ['0deg', '360deg'] });

  useEffect(() => {
    progress.stopAnimation();
    wheelSpin.stopAnimation();
    progress.setValue(0);
    wheelSpin.setValue(0);

    if (reduceMotion) {
      if (mode === 'transition') onFinished?.();
      return;
    }

    const wheels = Animated.loop(
      Animated.timing(wheelSpin, {
        toValue: 1,
        duration: 520,
        easing: Easing.linear,
        useNativeDriver: true,
      }),
    );

    if (mode === 'loading') {
      wheels.start();
      const drive = Animated.loop(
        Animated.sequence([
          Animated.timing(progress, {
            toValue: 1,
            duration: 1550,
            easing: Easing.inOut(Easing.quad),
            useNativeDriver: true,
          }),
          Animated.timing(progress, {
            toValue: 0,
            duration: 80,
            easing: Easing.linear,
            useNativeDriver: true,
          }),
        ]),
      );
      drive.start();
      return () => {
        drive.stop();
        wheels.stop();
      };
    }

    wheels.start();
    const drive = Animated.timing(progress, {
      toValue: 1,
      duration: 480,
      easing: Easing.out(Easing.cubic),
      useNativeDriver: true,
    });
    drive.start(({ finished }) => {
      wheels.stop();
      if (finished) onFinished?.();
    });
    return () => {
      drive.stop();
      wheels.stop();
    };
  }, [mode, onFinished, progress, reduceMotion, wheelSpin]);

  return (
    <View style={styles.wrap} accessibilityRole="progressbar" accessibilityLabel={label ?? 'Le tuk-tuk arrive'}>
      <View style={[styles.track, { width: trackWidth }]}>
        <View style={styles.road} />
        <Animated.View style={[styles.vehicle, { transform: [{ translateX: x }] }]}>
          <View style={styles.canopy}>
            <View style={styles.window} />
            <View style={styles.roofStripe} />
          </View>
          <View style={styles.body}>
            <View style={styles.frontLamp} />
            <View style={styles.bodyStripe} />
          </View>
          <View style={styles.wheels}>
            <Animated.View style={[styles.wheel, { transform: [{ rotate: rotation }] }]}>
              <View style={styles.axle} />
            </Animated.View>
            <Animated.View style={[styles.wheel, { transform: [{ rotate: rotation }] }]}>
              <View style={styles.axle} />
            </Animated.View>
          </View>
          <Text style={styles.miniLabel}>501</Text>
        </Animated.View>
      </View>
      {label ? <Text style={styles.label}>{label}</Text> : null}
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { alignItems: 'center', justifyContent: 'center', paddingVertical: 3 },
  track: { height: 38, justifyContent: 'center' },
  road: { position: 'absolute', left: 0, right: 0, bottom: 3, borderBottomWidth: StyleSheet.hairlineWidth, borderColor: '#B7C1CA' },
  vehicle: { width: 54, height: 34, justifyContent: 'flex-end' },
  canopy: { position: 'absolute', top: 2, left: 13, width: 28, height: 19, backgroundColor: '#F4B942', borderTopLeftRadius: 9, borderTopRightRadius: 7, borderBottomLeftRadius: 2, borderBottomRightRadius: 2 },
  window: { position: 'absolute', left: 4, top: 4, width: 18, height: 10, borderRadius: 3, backgroundColor: '#DCEEFF' },
  roofStripe: { position: 'absolute', left: 1, right: 1, top: 1, height: 3, borderTopLeftRadius: 8, borderTopRightRadius: 8, backgroundColor: '#E39B22' },
  body: { position: 'absolute', left: 4, right: 2, bottom: 8, height: 13, borderRadius: 5, borderBottomRightRadius: 9, backgroundColor: '#208B5A' },
  frontLamp: { position: 'absolute', right: 1, top: 4, width: 4, height: 4, borderRadius: 2, backgroundColor: '#FFF4B8' },
  bodyStripe: { position: 'absolute', left: 5, right: 8, top: 5, height: 2, borderRadius: 2, backgroundColor: '#A9D5B6' },
  wheels: { position: 'absolute', left: 10, right: 9, bottom: 1, flexDirection: 'row', justifyContent: 'space-between' },
  wheel: { width: 11, height: 11, borderRadius: 6, borderWidth: 2, borderColor: '#263238', backgroundColor: '#F7F7F2', alignItems: 'center', justifyContent: 'center' },
  axle: { width: 3, height: 3, borderRadius: 2, backgroundColor: '#263238' },
  miniLabel: { position: 'absolute', left: 19, top: 15, color: '#173B2C', fontSize: 5, fontWeight: '800' },
  label: { color: '#6C6C70', fontSize: 13, marginTop: 1, textAlign: 'center' },
});
