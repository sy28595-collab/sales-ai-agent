/* SalesAI robot: idle waves, hand-specific pointer reactions and expressive face states. */
document.addEventListener("DOMContentLoaded", () => {
  const robot = document.getElementById("aboutRobot");
  if (!robot) return;

  const leftArm = robot.querySelector(".robot-arm-left");
  const rightArm = robot.querySelector(".robot-arm-right");
  const face = robot.querySelector(".robot-face");
  const antenna = robot.querySelector(".robot-antenna");
  const eyes = robot.querySelectorAll(".robot-eye");
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  let idleTimer;
  let moodTimer;
  let activeArmTimer;

  const wave = (arm) => {
    if (!arm || reduceMotion) return;
    arm.classList.remove("is-arm-hover");
    void arm.offsetWidth;
    arm.classList.add("is-arm-hover");
    clearTimeout(activeArmTimer);
    activeArmTimer = setTimeout(() => arm.classList.remove("is-arm-hover"), 1250);
  };

  const resetMood = () => {
    face.classList.remove("is-happy", "is-sad");
    antenna.classList.remove("is-drooped");
  };

  const setHappy = () => {
    clearTimeout(moodTimer);
    face.classList.remove("is-sad");
    antenna.classList.remove("is-drooped");
    face.classList.add("is-happy");
  };

  const setSad = () => {
    clearTimeout(moodTimer);
    face.classList.remove("is-happy");
    face.classList.add("is-sad");
    antenna.classList.add("is-drooped");
    moodTimer = setTimeout(resetMood, 3200);
  };

  const scheduleIdleWave = () => {
    if (reduceMotion || document.hidden) return;
    clearTimeout(idleTimer);
    const delay = 6500 + Math.random() * 4500;
    idleTimer = setTimeout(() => {
      wave(Math.random() > 0.5 ? rightArm : leftArm);
      scheduleIdleWave();
    }, delay);
  };

  robot.addEventListener("pointermove", (event) => {
    const box = robot.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width - 0.5;
    const y = (event.clientY - box.top) / box.height - 0.5;
    robot.style.setProperty("--robot-rotate", `${(x * 7).toFixed(1)}deg`);
    eyes.forEach((eye) => {
      eye.style.transform = `translate(${(x * 3).toFixed(1)}px, ${(y * 2).toFixed(1)}px)`;
    });
  });

  leftArm.addEventListener("pointerenter", () => wave(leftArm));
  rightArm.addEventListener("pointerenter", () => wave(rightArm));
  face.addEventListener("pointerenter", setHappy);
  face.addEventListener("pointerleave", resetMood);
  face.addEventListener("click", (event) => {
    event.stopPropagation();
    setSad();
  });

  robot.addEventListener("pointerleave", () => {
    eyes.forEach((eye) => eye.style.transform = "");
    robot.style.removeProperty("--robot-rotate");
    resetMood();
  });

  robot.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      setHappy();
      wave(rightArm);
    }
  });

  document.addEventListener("visibilitychange", () => {
    if (document.hidden) clearTimeout(idleTimer);
    else scheduleIdleWave();
  });

  scheduleIdleWave();
});