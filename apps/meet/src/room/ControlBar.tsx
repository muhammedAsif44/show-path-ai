import { Mic, MicOff, MonitorUp, PhoneOff, Video, VideoOff } from 'lucide-react';

import { Button } from '@/components/ui/button';
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip';
import { cn } from '@/lib/utils';

interface Props {
  micOn: boolean;
  camOn: boolean;
  micPending?: boolean;
  camPending?: boolean;
  onToggleMic: () => void;
  onToggleCam: () => void;
  onLeave: () => void;
}

/** Big, clear buttons. Each says what it is in words, and says "on" or "off" to assistive tech. */
export function ControlBar({
  micOn,
  camOn,
  micPending,
  camPending,
  onToggleMic,
  onToggleCam,
  onLeave,
}: Props) {
  return (
    <div
      role="toolbar"
      aria-label="Meeting controls"
      className="flex flex-wrap items-center justify-center gap-3"
    >
      <ToggleButton
        label="Microphone"
        on={micOn}
        pending={micPending}
        onClick={onToggleMic}
        iconOn={Mic}
        iconOff={MicOff}
      />
      <ToggleButton
        label="Camera"
        on={camOn}
        pending={camPending}
        onClick={onToggleCam}
        iconOn={Video}
        iconOff={VideoOff}
      />

      {/*
        SHARE SCREEN goes here. It is built in module P6 (needs the Helper extension and the
        screen-share track). Until then this is a disabled, clearly marked placeholder.
      */}
      <Tooltip>
        <TooltipTrigger asChild>
          <span tabIndex={0} data-testid="share-screen-slot" className="rounded-full">
            <Button
              variant="outline"
              size="lg"
              disabled
              className="h-12 rounded-full px-6 text-base"
            >
              <MonitorUp /> Share screen
            </Button>
          </span>
        </TooltipTrigger>
        <TooltipContent>Screen sharing arrives in the next update</TooltipContent>
      </Tooltip>

      <Button
        size="lg"
        onClick={onLeave}
        className="h-12 rounded-full bg-destructive px-6 text-base text-white hover:bg-destructive/90"
      >
        <PhoneOff /> Leave
      </Button>
    </div>
  );
}

interface ToggleProps {
  label: string;
  on: boolean;
  pending: boolean | undefined;
  onClick: () => void;
  iconOn: typeof Mic;
  iconOff: typeof MicOff;
}

function ToggleButton({
  label,
  on,
  pending,
  onClick,
  iconOn: IconOn,
  iconOff: IconOff,
}: ToggleProps) {
  const Icon = on ? IconOn : IconOff;
  return (
    <Button
      variant="outline"
      size="lg"
      aria-pressed={on}
      disabled={pending}
      onClick={onClick}
      className={cn(
        'h-12 rounded-full px-6 text-base',
        !on && 'border-foreground bg-foreground text-white hover:bg-foreground/90 hover:text-white',
      )}
    >
      <Icon /> {label} {on ? 'on' : 'off'}
    </Button>
  );
}
