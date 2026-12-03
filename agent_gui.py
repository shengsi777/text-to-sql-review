"""Local task browser and single-question runner for the Text-to-SQL agent."""
import csv
import json
import queue
import threading
import tkinter as tk
import uuid
from datetime import datetime
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText

from dev_data import DEV_IDS, FILES, RAW, ROOT, verify
from model_api import Model
from run_agent import inputs, run_question, save_trace


TITLES = (
    "SAT 优秀学校的免费餐资格率", "地方资助学校的入学人数差",
    "餐食人数前五的学校", "橙县合并学校的类型比例",
    "数学平均分第七的学校", "洛杉矶县非特许学校数量",
    "幼儿园至九年级的学校", "按管理员查免费餐比例",
    "圣贝纳迪诺的管理员邮箱", "三所高中里哪所人数最多",
)
TASKS = (
    "筛出学校级 SAT 优秀率高于 0.3 的学校，找出其中 5–17 岁学生免费餐资格率的最大值。",
    "计算地方资助学校 K–12 与 5–17 岁入学人数之差，列出差值高于该组平均值的学校名称和 DOC 类型。",
    "在所有权代码为 66 的学校中，按 K–12 免费或减价餐人数取前五，给出各校资格率，保留六位小数。",
    "比较橙县已合并学校中统一学区与小学学区的学校数量，求前者与后者的比值。",
    "按有记录的数学平均分从高到低排列学校，找出第七所，返回它的邮寄街道地址和校名。",
    "统计洛杉矶县的非特许学校中，K–12 免费餐比例低于 0.18% 的学校数量。",
    "列出洛杉矶县实际服务年级从幼儿园到九年级的学校，并给出各校 5–17 岁学生免费或减价餐资格百分比。",
    "找到管理员名字为 Alusine 的学校，返回 K–12 免费餐资格百分比和学区代码。",
    "找出圣贝纳迪诺市及同名县内、隶属统一学区且在 2009 或 2010 年开办的公立初中，列出管理员邮箱并去重。",
    "比较题中三个学校代码对应的高中，返回 5–17 岁入学人数最多学校的五位 NCES 编号，并列时全部返回。",
)
BRANCHES = {
    "direct": ("直接生成", "根据题目、提示和表结构生成初稿，再交给 SQLite 执行。"),
    "self_review": ("模型自查", "从同一份初稿开始，只看题目、提示和表结构，检查并执行最终 SQL。"),
    "feedback_review": ("带反馈复查", "从同一份初稿开始，同时查看初稿执行时的报错或前三行结果，再复查并执行。"),
}
INK, MUTED, TEAL, PALE = "#182d35", "#49616b", "#00695e", "#eef4f3"
FONT = "Microsoft YaHei UI"


def history(qid):
    records = []
    for path in (ROOT / "runs").glob(f"*/{qid}.json"):
        try:
            trace = json.loads(path.read_text(encoding="utf-8"))
            if trace.get("mode") != "live" or trace["question"]["question_id"] != qid:
                continue
            date = datetime.fromisoformat(trace["utc"]).astimezone()
            label = date.strftime("%m-%d %H:%M:%S") + "  ·  " + path.parent.name[:8]
            records.append((date, label, path, trace))
        except (OSError, ValueError, KeyError):
            continue
    return sorted(records, key=lambda item: item[0], reverse=True)


def live_run(question, events):
    try:
        for name, (_, digest) in FILES.items():
            verify(RAW / name, digest)
        model = Model("deepseek", "deepseek-flash")
        steps = iter(("正在生成共享 SQL 初稿…", "正在自查初稿…", "正在结合执行反馈复查…"))

        def ask(messages):
            events.put(("progress", next(steps)))
            return model(messages)

        trace = run_question(question, ask)
        trace.update(mode="live", provider="deepseek", requested_model="deepseek-flash")
        folder = ROOT / "runs" / uuid.uuid4().hex
        folder.mkdir(parents=True)
        path = save_trace(folder, question["question_id"], trace)
        events.put(("saved", path))
    except Exception as exc:
        events.put(("error", str(exc)))


class Dashboard:
    def __init__(self, root):
        self.root = root
        self.questions = {q["question_id"]: q for q in inputs(DEV_IDS)}
        self.events = queue.Queue()
        self.busy = False
        self.qid = 4
        self.branch = "direct"
        root.title("Text-to-SQL · Agent 工作台")
        root.geometry("1100x780")
        root.minsize(850, 640)
        root.configure(bg="white")
        root.protocol("WM_DELETE_WINDOW", self.close)

        side = tk.Frame(root, bg=INK, padx=14, pady=22)
        side.pack(side="left", fill="y")
        self.label(side, "Text-to-SQL", 18, "white", True)
        self.label(side, "开发集  /  10 道任务", 11, "#adc7cb", pady=10)
        self.listbox = tk.Listbox(side, font=(FONT, 11), width=25, height=17,
                                  bg=INK, fg="white", selectbackground=TEAL, selectforeground="white",
                                  activestyle="none", exportselection=False, highlightthickness=0, bd=0)
        for i in DEV_IDS:
            self.listbox.insert("end", f"{i:02d}   {TITLES[i]}")
        self.listbox.pack(fill="x", pady=6)
        self.listbox.selection_set(4)
        self.listbox.bind("<<ListboxSelect>>", self.select_task)

        pane = tk.Frame(root, bg="white", padx=24, pady=16)
        pane.pack(side="left", fill="both", expand=True)
        self.meta = self.label(pane, "", 10, TEAL, True)
        self.heading = self.label(pane, "", 20, INK, True)
        self.task = self.label(pane, "", 12, INK, pady=4)
        self.original = self.label(pane, "", 10, MUTED, pady=3)
        pane.bind("<Configure>", lambda e: self.wrap(e.width))

        row = tk.Frame(pane, bg="white")
        row.pack(fill="x", pady=(10, 3))
        self.go = tk.Button(row, text="运行本题", command=self.start, bg=TEAL, fg="white",
                            font=(FONT, 11, "bold"), padx=16, relief="flat", cursor="hand2")
        self.go.pack(side="left")
        tk.Label(row, text="DeepSeek Flash · 最多 3 次 API 调用", font=(FONT, 10),
                 bg="white", fg=MUTED).pack(side="left", padx=10)
        self.status = self.label(pane, "", 10, TEAL)

        controls = tk.Frame(pane, bg=PALE, padx=9, pady=7)
        controls.pack(fill="x", pady=(8, 6))
        tk.Label(controls, text="运行记录", bg=PALE, fg=INK, font=(FONT, 10)).pack(side="left")
        self.pick = ttk.Combobox(controls, state="readonly", width=29)
        self.pick.pack(side="left", padx=8)
        self.pick.bind("<<ComboboxSelected>>", lambda _: self.render())

        tabs = tk.Frame(pane, bg="white")
        tabs.pack(fill="x")
        self.tabs = {}
        for name, (title, _) in BRANCHES.items():
            button = tk.Button(tabs, text=title, command=lambda n=name: self.select_branch(n),
                               relief="flat", padx=12, pady=4, font=(FONT, 11), cursor="hand2")
            button.pack(side="left", padx=(0, 4))
            self.tabs[name] = button

        self.detail = ScrolledText(pane, wrap="word", bg="white", fg=INK, bd=0,
                                   font=(FONT, 11), padx=5, pady=5, height=6)
        self.detail.pack(fill="both", expand=True, pady=(6, 0))
        self.detail.tag_configure("heading", font=(FONT, 11, "bold"), foreground=TEAL, spacing1=8)
        self.detail.tag_configure("code", font=("Consolas", 11), background=PALE)
        self.load_task()

    @staticmethod
    def label(parent, text, size, color, bold=False, pady=0):
        widget = tk.Label(parent, text=text, font=(FONT, size, "bold" if bold else "normal"),
                          bg=parent.cget("bg"), fg=color, anchor="w", justify="left", wraplength=690)
        widget.pack(fill="x", pady=pady)
        return widget

    def wrap(self, width):
        for widget in (self.task, self.original, self.status):
            widget.configure(wraplength=max(300, width - 56))

    def select_task(self, _):
        selected = self.listbox.curselection()
        if selected and not self.busy and selected[0] != self.qid:
            self.qid = selected[0]
            self.branch = "direct"
            self.load_task()

    def load_task(self, preferred=None):
        question = self.questions[self.qid]
        self.meta.configure(text=f"任务 {self.qid:02d}   /   {question['db_id']}")
        self.heading.configure(text=TITLES[self.qid])
        self.task.configure(text=TASKS[self.qid])
        self.original.configure(text=question["question"])
        self.records = history(self.qid)
        self.pick.configure(values=[r[1] for r in self.records])
        if self.records:
            self.pick.current(next((i for i, r in enumerate(self.records) if r[2] == preferred), 0))
        else:
            self.pick.set("")
        self.status.configure(text="正在查看已保存的记录 · 浏览不消耗 API 额度" if self.records else "暂无运行记录")
        self.render()

    def select_branch(self, name):
        self.branch = name
        self.render()

    def render(self):
        for name, button in self.tabs.items():
            active = self.branch == name
            button.configure(bg=TEAL if active else PALE, fg="white" if active else INK)
        out = self.detail
        out.configure(state="normal")
        out.delete("1.0", "end")
        out.insert("end", BRANCHES[self.branch][1] + "\n")
        if self.records:
            _, _, path, trace = self.records[self.pick.current()]
            branch = trace["strategies"][self.branch]
            result = branch.get("result", {})
            calls = [trace["calls"][key] for key in branch["call_ids"]]
            usage = [(c.get("usage") or {}).get("total_tokens") for c in calls]
            tokens = str(sum(usage)) if all(isinstance(n, int) for n in usage) else "未记录"
            status = result.get("status", branch.get("status", "未知"))
            score = "未评分"
            report = path.parent / "comparison.csv"
            if report.exists():
                with report.open(encoding="utf-8-sig", newline="") as stream:
                    for row in csv.DictReader(stream):
                        if row["question_id"] == str(self.qid) and row["strategy"] == self.branch:
                            score = "严格匹配" if row["match"] == "True" else "严格不匹配"
                            break
            out.insert("end", f"执行状态  {'成功' if status == 'ok' else status}     参考结果  {score}\n", "heading")
            seconds = sum(c["seconds"] for c in calls)
            out.insert("end", f"含共享初稿的模型调用   {len(calls)} 次   ·   {tokens} tokens   ·   {seconds:.2f} 秒\n")
            out.insert("end", "生成的 SQL\n", "heading")
            out.insert("end", (branch.get("sql") or "未生成 SQL") + "\n", "code")
            out.insert("end", "执行结果预览\n", "heading")
            errors = [c["error"] for c in calls if c.get("error")]
            if status == "ok":
                out.insert("end", "    |    ".join(result["columns"]) + "\n")
                for row in result["rows"]:
                    out.insert("end", "    |    ".join("NULL" if v is None else str(v) for v in row) + "\n")
                if not result["rows"]:
                    out.insert("end", "0 行\n")
                if result["truncated"]:
                    out.insert("end", "仅显示前三行\n")
            else:
                out.insert("end", result.get("error") or "；".join(errors) or status)
        else:
            out.insert("end", "\n运行本题后，可在这里查看 SQL 和数据库返回的结果。")
        out.configure(state="disabled")

    def start(self):
        if self.busy:
            return
        self.busy = True
        self.go.configure(state="disabled")
        self.listbox.configure(state="disabled")
        self.status.configure(text="正在核对开发数据…")
        threading.Thread(target=live_run, args=(self.questions[self.qid], self.events), daemon=True).start()
        self.root.after(100, self.poll)

    def poll(self):
        while not self.events.empty():
            kind, value = self.events.get_nowait()
            if kind == "progress":
                self.status.configure(text=value)
                continue
            self.busy = False
            self.go.configure(state="normal")
            self.listbox.configure(state="normal")
            if kind == "saved":
                self.load_task(value)
                self.status.configure(text="本次运行记录已保存")
            else:
                self.status.configure(text="运行失败：" + value)
        if self.busy:
            self.root.after(100, self.poll)

    def close(self):
        if not self.busy or messagebox.askyesno("关闭工作台", "本题正在运行。现在关闭可能无法保存本次结果，确定关闭吗？"):
            self.root.destroy()


if __name__ == "__main__":
    root = tk.Tk()
    try:
        Dashboard(root)
    except (OSError, ValueError, KeyError) as exc:
        messagebox.showerror("开发数据无法读取", f"请先在项目目录运行 python dev_data.py。\n\n{exc}")
        root.destroy()
    else:
        root.mainloop()
