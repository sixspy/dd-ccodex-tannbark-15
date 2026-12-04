const ViewLoading = {
  props: { canWrite: Boolean },
  emits: ["msg"],
  data() {
    return {
      feed: [],
      releases: [],
      form: { release_code: "", bin_id: null, qty_m2: 1.0, memo: "" },
    };
  },
  async mounted() {
    await this.reload();
  },
  methods: {
    async reload() {
      try {
        const [f, r] = await Promise.all([BarkApi.loadingFeed(), BarkApi.loadingReleases()]);
        this.feed = f.items || [];
        this.releases = r.items || [];
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
    async doRelease() {
      try {
        await BarkApi.loadingRelease({
          release_code: this.form.release_code,
          bin_id: Number(this.form.bin_id),
          qty_m2: Number(this.form.qty_m2),
          memo: this.form.memo,
        });
        this.$emit("msg", "正式装车放行");
        await this.reload();
      } catch (e) {
        this.$emit("msg", e.message);
      }
    },
  },
  template: `
  <div>
    <div class="panel">
      <h3>装车放行</h3>
      <p style="font-size:0.82rem;color:#c4a574">可放状态由后端按扣留票据实时导出：扣留未销号即禁放，不得以页面色标代替核验。</p>
      <table class="data">
        <thead><tr><th>库位</th><th>批次</th><th>在库㎡</th><th>扣留票</th><th>扣留状态</th><th>装车闸</th></tr></thead>
        <tbody>
          <tr v-for="r in feed" :key="r.bin_id">
            <td>{{ r.bin_code }}</td><td>{{ r.lot_id ?? '—' }}</td><td>{{ r.used_m2 }}</td>
            <td>{{ r.hold_code || '—' }}</td>
            <td><span class="tag" :class="r.hold_status==='未销号'?'bad':'ok'">{{ r.hold_status }}</span></td>
            <td><span class="tag" :class="r.releasable?'ok':'bad'">{{ r.gate_status }}</span></td>
          </tr>
        </tbody>
      </table>
    </div>
    <div class="panel" v-if="canWrite">
      <h3>正式装车</h3>
      <div class="row">
        <label>装车单号<input v-model="form.release_code"/></label>
        <label>库位<select v-model="form.bin_id"><option :value="null">选择</option>
          <option v-for="r in feed" :key="r.bin_id" :value="r.bin_id" :disabled="!r.releasable">{{ r.bin_code }} · {{ r.gate_status }}</option></select></label>
        <label>装车㎡<input type="number" step="0.1" v-model.number="form.qty_m2"/></label>
        <label>备注<input v-model="form.memo"/></label>
        <button class="btn" :disabled="!(feed.find(x=>x.bin_id===Number(form.bin_id))||{}).releasable" @click="doRelease">确认装车</button>
      </div>
      <p style="font-size:0.78rem;color:#8a9468">甲路径：扣留核验与正式装车写入同事务；核验失败正式区不增行。</p>
    </div>
    <div class="panel">
      <h3>正式装车记录</h3>
      <table class="data">
        <thead><tr><th>单号</th><th>库位</th><th>批次</th><th>㎡</th><th>状态</th><th>写路径</th><th>扣留核验</th><th>操作员</th></tr></thead>
        <tbody>
          <tr v-for="r in releases" :key="r.id">
            <td>{{ r.release_code }}</td><td>{{ r.bin_code }}</td><td>{{ r.lot_code }}</td>
            <td>{{ r.qty_m2 }}</td><td>{{ r.status }}</td><td>{{ r.write_path }}</td>
            <td>{{ r.hold_check }}</td><td>{{ r.operator }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
  `,
};
