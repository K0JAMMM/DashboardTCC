// ---------------------------------------------------------------------------
// Alarme sonoro gerado no navegador (Web Audio API) - sem arquivo de som.
// Toca uma sequencia de "beeps" por ~5s quando uma sala entra em atencao/critico.
// ---------------------------------------------------------------------------

let alarmeAtivo = false; // evita sobrepor varios alarmes ao mesmo tempo

export function tocarAlarme(nivel = "atencao", duracaoMs = 5000) {
  if (alarmeAtivo) return; // ja esta tocando
  const AC = window.AudioContext || window.webkitAudioContext;
  if (!AC) return;

  let ctx;
  try {
    ctx = new AC();
  } catch {
    return;
  }
  // navegadores podem suspender o audio ate uma interacao do usuario
  if (ctx.state === "suspended") ctx.resume().catch(() => {});

  alarmeAtivo = true;

  const critico = nivel === "critico";
  const freq = critico ? 880 : 620; // critico mais agudo
  const beep = critico ? 0.18 : 0.25; // duracao de cada beep (s)
  const gap = critico ? 0.12 : 0.28; // silencio entre beeps (s)
  const volume = 0.22;

  let t = ctx.currentTime + 0.02;
  const fim = ctx.currentTime + duracaoMs / 1000;

  while (t < fim) {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = "square";
    osc.frequency.value = freq;
    osc.connect(gain);
    gain.connect(ctx.destination);

    // envelope para evitar estalos
    gain.gain.setValueAtTime(0.0001, t);
    gain.gain.exponentialRampToValueAtTime(volume, t + 0.01);
    gain.gain.setValueAtTime(volume, t + beep - 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, t + beep);

    osc.start(t);
    osc.stop(t + beep);
    t += beep + gap;
  }

  // encerra tudo apos a duracao
  setTimeout(() => {
    alarmeAtivo = false;
    ctx.close().catch(() => {});
  }, duracaoMs + 400);
}
