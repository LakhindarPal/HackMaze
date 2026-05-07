function adminPanel() {
  return {
    stats: { total: 0, active: 0, waiting: 0, completed: 0, quitted: 0 },
    leaderboard: [],
    heatmapData: [],
    init() {
      this.fetchData();
      setInterval(() => this.fetchData(), 2000);
    },
    async fetchData() {
      try {
        const res = await fetch("/admin/api/data");
        const data = await res.json();
        this.stats = data.stats;
        this.leaderboard = data.leaderboard;
        const activeTotal =
          data.stats.active + data.stats.completed + data.stats.quitted || 1;
        this.heatmapData = Object.keys(data.heatmap)
          .sort()
          .map((n) => ({
            name: n,
            count: data.heatmap[n],
            percent: Math.min((data.heatmap[n] / activeTotal) * 100, 100),
            color: data.heatmap[n] > 3 ? "var(--danger)" : "var(--primary)",
          }));
      } catch (e) {}
    },
  };
}
