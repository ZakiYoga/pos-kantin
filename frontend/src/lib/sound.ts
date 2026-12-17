let ctx: AudioContext | null = null;

function beep(freq: number, start: number, duration: number, volume = 0.2) {
  const c = ctx!;
  const t0 = c.currentTime + start;
  const t1 = t0 + duration;

  const osc = c.createOscillator();
  const gain = c.createGain();

  osc.type = "square";
  osc.frequency.value = freq;

  // Envelope: naik cepat, turun cepat, supaya tidak ada bunyi "klik"
  gain.gain.setValueAtTime(0, t0);
  gain.gain.linearRampToValueAtTime(volume, t0 + 0.004);
  gain.gain.setValueAtTime(volume, t1 - 0.008);
  gain.gain.linearRampToValueAtTime(0, t1);

  osc.connect(gain).connect(c.destination);
  osc.start(t0);
  osc.stop(t1 + 0.01);
}

export function playSound(type: "success" | "error") {
  ctx ??= new AudioContext();
  void ctx.resume();

  if (type === "success") {
    beep(2000, 0, 0.16, 0.5);
  } else {
    beep(500, 0, 0.12, 0.2);
    beep(500, 0.17, 0.12, 0.2);
    beep(500, 0.34, 0.12, 0.2);
  }
}