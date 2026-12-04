const ViewQuarantine = {
  props: { canWrite: Boolean },
  emits: ["msg"],
  data() {
    return {
      feed: [],
      holds: [],
      form: { hold_code: "", lot_id: null, reason: "" },
      releaseMemo: {},
    };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const [f, h] = await Promise.all([BarkApi.quarantineFeed(), BarkApi.holds()]);
        this.feed = f.items || [];
        this.holds = h.items || [];
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async place() {
      try {
        await BarkApi.placeHold({
          hold_code: this.form.hold_code,
          lot_id: Number(this.form.lot_id),
          reason: this.form.reason,
        });
        this.$emit("msg", "扣留票已登记");
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async clear(h) {
      try {
        await BarkApi.releaseHold(h.id, { memo: this.releaseMemo[h.id] || "" });
        this.$emit("msg", "扣留已销号");
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="panel">
      <h3>检疫扣留</h3>
      <p style="font-size:0.82rem;color:#c4a574">扣留票未销号，装车闸必须同步禁放。本页只管扣留票据，不代替装车页通读。</p>
      <table class="data">
        <thead><tr><th>批号</th><th>批次状态</th><th>扣留单号</th><th>扣留状态</th><th>事由</th><th></th></tr></thead>
        <tbody>
          <tr v-for="r in feed" :key="r.lot_id">
            <td>{{ r.lot_code }}</td><td>{{ r.lot_status }}</td>
            <td>{{ r.hold_code || '—' }}</td>
            <td><span class="tag" :class="r.hold_status==='未销号'?'bad':(r.hold_status==='已销号'?'ok':'wait')">{{ r.hold_status }}</span></td>
            <td>{{ r.hold_reason || '—' }}</td>
            <td><button class="btn" v-if="canWrite && r.hold_status==='未销号'" @click="clear({id:r.hold_id})">销号</button></td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel" v-if="canWrite">
      <h3>登记扣留票</h3>
      <div class="row">
        <label>扣留单号<input v-model="form.hold_code"/></label>
        <label>批次<select v-model="form.lot_id"><option :value="null">选择</option>
          <option v-for="r in feed" :key="r.lot_id" :value="r.lot_id">{{ r.lot_code }}</option></select></label>
        <label>事由<input v-model="form.reason"/></label>
        <button class="btn" @click="place">登记扣留</button>
      </div>
    </div>
    <div class="panel">
      <h3>扣留留痕</h3>
      <table class="data">
        <thead><tr><th>单号</th><th>批号</th><th>状态</th><th>登记人</th><th>销号人</th><th>销号备注</th></tr></thead>
        <tbody>
          <tr v-for="h in holds" :key="h.id">
            <td>{{ h.hold_code }}</td><td>{{ h.lot_code }}</td><td>{{ h.status }}</td>
            <td>{{ h.placed_by }}</td><td>{{ h.released_by || '—' }}</td><td>{{ h.release_memo || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
  `,
};
