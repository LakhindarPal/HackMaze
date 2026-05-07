function gameLogic(userRoll, userName, userDept) {
  return {
    gameState: "START",
    userRoll,
    userName,
    userDept,
    roomID: "...",
    roomTitle: "",
    question: "",
    doors: [],
    answer: "",
    msg: "",
    doorsOpen: false,
    processing: false,
    canBacktrack: false,
    isSolved: false,
    remainingSeconds: 0,
    timerDisplay: "00:00",
    ticker: null,

    init() {
      history.pushState(null, null, location.href);
      window.onpopstate = () => history.go(1);
      document.addEventListener("visibilitychange", () => {
        if (document.hidden && this.gameState === "PLAYING")
          this.triggerLockdown();
      });
      window.addEventListener("blur", () => {
        if (this.gameState === "PLAYING") this.triggerLockdown();
      });
    },
    enterFullscreen() {
      document.documentElement.requestFullscreen().catch((e) => {});
      this.gameState = "PLAYING";
      this.fetchRoom();
    },
    triggerLockdown() {
      this.gameState = "LOCKED";
      fetch("/api/log_breach", { method: "POST" });
    },
    resumeGame() {
      document.documentElement.requestFullscreen().catch((e) => {});
      this.gameState = "PLAYING";
    },
    async fetchRoom() {
      try {
        const res = await fetch("/api/room_data");
        if (res.status === 401) window.location.href = "/";
        const data = await res.json();
        if (data.status === "finished") window.location.href = "/result";

        this.roomID = data.current_room_id;
        this.roomTitle = data.room_title;
        this.question = data.question;
        this.doors = data.doors;
        this.isSolved = data.is_solved;
        this.doorsOpen = this.isSolved;
        this.canBacktrack = data.has_history;

        this.remainingSeconds = data.remaining_seconds || 0;
        this.startCountdown();

        if (window.renderVizGraph) window.renderVizGraph(data.graph_def);
        this.answer = "";
        this.msg = "";
      } catch (e) {
        this.msg = "Connection Error.";
      }
    },
    startCountdown() {
      if (this.ticker) clearInterval(this.ticker);
      this.updateTimerDisplay();
      this.ticker = setInterval(() => {
        if (this.remainingSeconds > 0) {
          this.remainingSeconds--;
          this.updateTimerDisplay();
        } else {
          clearInterval(this.ticker);
          window.location.href = "/result";
        }
      }, 1000);
    },
    updateTimerDisplay() {
      const m = Math.floor(this.remainingSeconds / 60);
      const s = this.remainingSeconds % 60;
      this.timerDisplay = `${m < 10 ? "0" + m : m}:${s < 10 ? "0" + s : s}`;
    },
    async jumpTo(targetId) {
      if (this.processing || (this.cooldown > 0 && !this.isSolved)) return;
      this.msg = "Fast Traveling...";
      this.processing = true;
      try {
        const res = await fetch("/api/jump", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ room_id: targetId }),
        });
        const data = await res.json();
        if (data.status === "moved") this.fetchRoom();
        else if (data.status === "finished") window.location.href = "/result";
      } catch (e) {}
      this.processing = false;
    },
    async backtrack() {
      this.processing = true;
      try {
        const res = await fetch("/api/backtrack", { method: "POST" });
        const data = await res.json();
        if (data.status === "moved") this.fetchRoom();
        else if (data.status === "finished") window.location.href = "/result";
      } catch (e) {}
      this.processing = false;
    },
    async submit() {
      if (!this.answer) return;
      this.processing = true;
      this.msg = "";
      try {
        const res = await fetch("/submit", {
          method: "POST",
          body: new URLSearchParams({ answer: this.answer }),
        });
        const data = await res.json();
        if (data.status === "correct") {
          this.doorsOpen = true;
          this.fetchRoom();
        } else if (data.status === "wrong") {
          this.msg = "Incorrect answer.";
          this.answer = "";
        }
      } catch (e) {}
      this.processing = false;
    },
    async move(i) {
      const res = await fetch("/api/move", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ index: i }),
      });
      const data = await res.json();
      if (data.status === "moved") this.fetchRoom();
      else if (data.status === "finished") window.location.href = "/result";
    },
    async quitGame() {
      if (!confirm("Are you sure? This cannot be undone.")) return;
      try {
        const res = await fetch("/api/quit", { method: "POST" });
        if ((await res.json()).status === "finished")
          window.location.href = "/result";
      } catch (e) {}
    },
  };
}

let viz = null;
if (typeof window !== "undefined" && window.Viz) {
  window.Viz.instance()
    .then((v) => {
      viz = v;
    })
    .catch((e) => console.error(e));
}

window.renderVizGraph = function (dotString) {
  if (!viz || !dotString) return;
  try {
    const svg = viz.renderSVGElement(dotString);
    const container = document.getElementById("viz-container");
    container.innerHTML = "";
    container.appendChild(svg);
    container.querySelectorAll(".node").forEach((node) => {
      node.addEventListener("click", () => {
        const gameEl = document.querySelector("[x-data]");
        if (gameEl) gameEl.__x.$data.jumpTo(node.id);
      });
    });
  } catch (e) {
    console.error(e);
  }
};
