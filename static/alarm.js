// Alarm sounds are made with the Web Audio API, so there are no sound files to load.
const Alarm = {
  audio: null,
  muted: false,

  // Browsers allow sound only after a click, so call this from a click.
  wake() {
    this.audio ??= new AudioContext();
    this.audio.resume();
  },

  tone(type, notes, volume) {
    const now = this.audio.currentTime;
    for (const [start, length, from, to] of notes) {
      const osc = this.audio.createOscillator();
      const gain = this.audio.createGain();
      osc.type = type;
      osc.frequency.setValueAtTime(from, now + start);
      osc.frequency.linearRampToValueAtTime(to ?? from, now + start + length);
      gain.gain.setValueAtTime(0, now + start);
      gain.gain.linearRampToValueAtTime(volume, now + start + 0.02);
      gain.gain.linearRampToValueAtTime(0, now + start + length);
      osc.connect(gain).connect(this.audio.destination);
      osc.start(now + start);
      osc.stop(now + start + length);
    }
  },

  play(event) {
    if (this.muted) return;
    const loud = event.volume / 100;
    if (this.audio && loud > 0) {
      if (event.sound === "beep") this.tone("sine", [[0, 0.18, 880], [0.25, 0.18, 880]], loud);
      if (event.sound === "bell") this.tone("triangle", [[0, 0.9, 1318], [0, 0.6, 1976]], loud * 0.7);
      if (event.sound === "buzzer") this.tone("square", [[0, 0.35, 150]], loud * 0.4);
      if (event.sound === "siren") this.tone("sawtooth", [[0, 0.5, 500, 1100], [0.5, 0.5, 1100, 500], [1, 0.5, 500, 1100]], loud * 0.4);
    }
    if (event.say && "speechSynthesis" in window) {
      speechSynthesis.cancel(); // the newest message matters most
      const speech = new SpeechSynthesisUtterance(event.say);
      speech.volume = loud;
      speechSynthesis.speak(speech);
    }
  },

  // Several alarms can arrive together. Sound for each would be noise, so play the last.
  playNewest(events) {
    if (events.length) this.play(events[events.length - 1]);
  },
};
