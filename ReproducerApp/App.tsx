import { useEffect, useState } from 'react';
import {
  Button,
  ScrollView,
  Settings,
  StyleSheet,
  Text,
  View,
} from 'react-native';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';

const ROWS = Array.from({ length: 300 }, (_, i) => i);

// Launch with `-autoMount N` to mount/unmount the list N times without tapping,
// so a profiler can be attached during the first few seconds.
const AUTO_MOUNT = Number(Settings.get('autoMount') ?? 0);
const START_DELAY_MS = 5000;

const sleep = (ms: number) => new Promise(r => setTimeout(r, ms));

function App() {
  const [mounted, setMounted] = useState(false);
  const [status, setStatus] = useState(
    AUTO_MOUNT ? `auto: waiting ${START_DELAY_MS}ms` : 'idle',
  );

  useEffect(() => {
    if (!AUTO_MOUNT) return;
    (async () => {
      await sleep(START_DELAY_MS);
      for (let i = 1; i <= AUTO_MOUNT; i++) {
        setStatus(`auto: mount ${i}/${AUTO_MOUNT}`);
        setMounted(true);
        await sleep(1500);
        if (i < AUTO_MOUNT) {
          setMounted(false);
          await sleep(1000);
        }
      }
      setStatus('auto: done');
    })();
  }, []);

  return (
    <SafeAreaProvider>
      <SafeAreaView style={styles.container}>
        <Button
          title={mounted ? 'Unmount list' : 'Mount list'}
          onPress={() => setMounted(m => !m)}
        />
        <Text style={styles.status}>{status}</Text>
        {mounted && (
          <ScrollView>
            {ROWS.map(i => (
              <Row key={i} index={i} />
            ))}
          </ScrollView>
        )}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

function Row({ index }: { index: number }) {
  return (
    <View style={styles.row}>
      <Text>Row {index}</Text>
      {index % 5 === 0 && (
        <View style={styles.card}>
          <Text>Card {index / 5}</Text>
        </View>
      )}
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: 'white' },
  status: { textAlign: 'center', color: 'gray', marginBottom: 8 },
  // Non-uniform border widths: always drawn with RCTGetBorderImage.
  row: {
    padding: 12,
    borderTopWidth: StyleSheet.hairlineWidth,
    borderTopColor: '#ccc',
  },
  // Uniform border, but no overflow: 'hidden', so also drawn with
  // RCTGetBorderImage rather than layer.borderWidth.
  card: {
    marginTop: 8,
    padding: 12,
    borderWidth: 1,
    borderRadius: 12,
    borderColor: '#3b82f6',
    backgroundColor: '#eff6ff',
  },
});

export default App;
