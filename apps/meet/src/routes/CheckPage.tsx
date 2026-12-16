import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';

import { Button } from '@/components/ui/button';
import {
  canShareScreen,
  checkHelper,
  isChromium,
  isPhone,
  level,
  type HelperCheck,
} from '@/lib/precheck';

type Result = 'ok' | 'problem' | 'todo';

function Check({
  title,
  result,
  help,
  children,
}: {
  title: string;
  result: Result;
  help: string;
  children?: React.ReactNode;
}) {
  const mark = { ok: '✓ OK', problem: '✗ Problem', todo: 'Not tested' }[result];
  return (
    <li className="space-y-2 rounded-2xl border p-4">
      <p className="flex justify-between gap-3 font-semibold">
        <span>{title}</span>
        <span className={result === 'problem' ? 'text-coral-text' : ''}>{mark}</span>
      </p>
      {result !== 'ok' && <p className="text-sm text-muted-foreground">{help}</p>}
      {children}
    </li>
  );
}

/** Microphone test: a bar that moves while you speak. */
function Microphone() {
  const [value, setValue] = useState(0);
  const [result, setResult] = useState<Result>('todo');
  const stop = useRef<() => void>(undefined);
  useEffect(() => () => stop.current?.(), []);

  const start = async () => {
    stop.current?.();
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const context = new AudioContext();
      const analyser = context.createAnalyser();
      context.createMediaStreamSource(stream).connect(analyser);
      const samples = new Uint8Array(analyser.fftSize);
      const timer = window.setInterval(() => {
        analyser.getByteTimeDomainData(samples);
        const now = level(samples);
        setValue(now);
        if (now > 0.1) setResult('ok'); // we heard you
      }, 100);
      stop.current = () => {
        window.clearInterval(timer);
        stream.getTracks().forEach((t) => t.stop());
        void context.close();
      };
    } catch {
      setResult('problem');
    }
  };

  return (
    <Check
      title="Microphone"
      result={result}
      help="Press the button, allow the microphone and say something. If it fails, allow the microphone from the icon in the address bar."
    >
      <meter className="h-3 w-full" min={0} max={1} value={value} aria-label="Microphone level" />
      <Button variant="outline" onClick={() => void start()}>
        Test microphone
      </Button>
    </Check>
  );
}

function Speaker() {
  const [result, setResult] = useState<Result>('todo');
  const play = () => {
    const context = new AudioContext();
    const tone = context.createOscillator();
    const gain = context.createGain();
    gain.gain.value = 0.2;
    tone.frequency.value = 440;
    tone.connect(gain).connect(context.destination);
    tone.start();
    tone.stop(context.currentTime + 0.8);
    tone.onended = () => void context.close();
  };
  return (
    <Check
      title="Speaker"
      result={result}
      help="Play the sound. If you hear nothing, check the volume and which speaker is selected."
    >
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={play}>
          Play sound
        </Button>
        <Button variant="outline" onClick={() => setResult('ok')}>
          I heard it
        </Button>
        <Button variant="outline" onClick={() => setResult('problem')}>
          I heard nothing
        </Button>
      </div>
    </Check>
  );
}

export function CheckPage() {
  const navigate = useNavigate();
  const [helper, setHelper] = useState<HelperCheck | 'checking'>('checking');
  useEffect(() => {
    void checkHelper().then(setHelper);
  }, []);
  const phone = isPhone(navigator.userAgent);
  const chromium = isChromium(navigator.userAgent);

  return (
    <main className="mx-auto max-w-xl space-y-4 p-6">
      <h1 className="text-2xl font-semibold">Check your laptop</h1>
      {phone && (
        <p role="alert" className="rounded-2xl border p-4">
          You are on a phone or tablet. Please use a laptop: screen sharing does not work here.
        </p>
      )}
      <ul className="space-y-3">
        <Check
          title="Browser"
          result={chromium && !phone ? 'ok' : 'problem'}
          help="Use Google Chrome or Microsoft Edge on a laptop."
        />
        <Check
          title="Screen sharing"
          result={!phone && canShareScreen(navigator) ? 'ok' : 'problem'}
          help="This browser cannot share the screen. Use Chrome or Edge on a laptop."
        />
        <Check
          title="Showpath Helper"
          result={helper === 'installed' ? 'ok' : helper === 'checking' ? 'todo' : 'problem'}
          help={
            helper === 'unknown'
              ? 'The Helper is not set up on this site. Arrows are then drawn on the shared picture.'
              : 'Install the Showpath Helper extension, then reload this page. Without it, arrows are drawn on the shared picture.'
          }
        />
        <Microphone />
        <Speaker />
      </ul>
      <Button variant="outline" onClick={() => void navigate(-1)}>
        Back to joining
      </Button>
    </main>
  );
}
