/* About page robot interaction: subtle pointer tracking and friendly response. */
document.addEventListener("DOMContentLoaded", () => {
  const robot = document.getElementById("aboutRobot");
  if (!robot) return;
  const eyes = robot.querySelectorAll(".robot-eye");
  let resetTimer;
  robot.addEventListener("pointermove", (event) => {
    const box = robot.getBoundingClientRect();
    const x = (event.clientX - box.left) / box.width - 0.5;
    const y = (event.clientY - box.top) / box.height - 0.5;
    robot.style.setProperty("--robot-rotate", `${(x * 10).toFixed(1)}deg`);
    eyes.forEach((eye) => {
      eye.style.transform = `translate(${(x * 4).toFixed(1)}px, ${(y * 3).toFixed(1)}px)`;
    });
  });
  const react = () => {
    robot.classList.add("is-reacting");
    clearTimeout(resetTimer);
    resetTimer = setTimeout(() => robot.classList.remove("is-reacting"), 1500);
  };
  robot.addEventListener("pointerenter", react);
  robot.addEventListener("click", react);
  robot.addEventListener("pointerleave", () => {
    eyes.forEach((eye) => eye.style.transform = "");
    robot.style.removeProperty("--robot-rotate");
    clearTimeout(resetTimer);
    resetTimer = setTimeout(() => robot.classList.remove("is-reacting"), 250);
  });
  robot.addEventListener("keydown", react);
});