const ViewOutbound = {
  emits: ["msg"],
  data() {
    return { items: [] };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const r = await BarkApi.outbound();
        this.items = r.items || [];
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="panel">
      <h3>出库</h3>
      <p style="font-size:0.82rem;color:#c4a574">出库只认正式装车行（甲路径）；影子/草稿不得出现在此。</p>
      <table class="data">
        <thead><tr><th>装车单号</th><th>库位</th><th>批次</th><th>㎡</th><th>扣留核验</th><th>时间</th></tr></thead>
        <tbody>
          <tr v-for="r in items" :key="r.id">
            <td>{{ r.release_code }}</td><td>{{ r.bin_code }}</td><td>{{ r.lot_code }}</td>
            <td>{{ r.qty_m2 }}</td><td>{{ r.hold_check }}</td><td>{{ r.created_at }}</td>
          </tr>
        </tbody>
      </table>
      <p v-if="!items.length" style="font-size:0.82rem;color:#8a9468">暂无正式装车记录。</p>
    </div>
  </div>
  `,
};
