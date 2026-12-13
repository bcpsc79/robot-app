export const config = {
  barCount: 15,
  messagesKept: 40,
  reconnectMs: 1500,
  disconnectGraceMs: 2500, // a shorter break is not shown
  cameraLingerMs: 3000, // the camera stays this long after the last face
  noticeMs: 5000,
  nameCardMs: 25000,
  lookLingerMs: 4000, // the camera stays up this long after the robot looks
  cameraProblemMs: 20000,
  cameraRetryMs: 3000,
  audioBacklogSeconds: 0.4,
  // The bars listen to high sounds, where voices are thin, so what they are fed
  // is boosted. Nobody hears it. Levels are 0 to 1.
  bars: {
    gate: 0.003, // quieter than this is room noise
    quietestPeak: 0.02, // never boost as if the loudest voice were softer than this
    level: 0.7, // what the loudest recent sound is raised to
    contrast: 3, // higher = soft and loud look more different
    peakFade: 0.995, // how fast an old loud sound is forgotten, per piece
  },
}
