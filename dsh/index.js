import { spawn } from "node:child_process"
import path from "node:path"
import { fileURLToPath } from "node:url"
import { defineTool } from "@deepseek-ai/dsh-tools"

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..")

const SPECS = [
  ["inspect_ui", "列出一个窗口的控件和 center。点击前先调用。可见名称就是页面内容，不要查看源代码。", {
    title: { type: "string", description: "窗口标题的一部分。空则前台窗口" },
    query: { type: "string", description: "按屏幕上看得见的词筛选" },
    limit: { type: "number", description: "10 到 150，默认 60" },
  }],
  ["screenshot", "截取全屏，只用于确认结果或列不出控件的界面。不要用它猜坐标。", {
    reason: { type: "string" },
  }],
  ["click", "按真实屏幕坐标点击。有 center 就直接用。", {
    x: { type: "number", required: true },
    y: { type: "number", required: true },
    button: { type: "string", description: "left、right 或 double" },
  }],
  ["type_text", "向当前焦点输入文字。输入前先点中输入框。", {
    text: { type: "string", required: true },
  }],
  ["press_keys", "按下组合键。不要用它打开网页源代码。", {
    keys: { type: "array", items: { type: "string" }, required: true },
  }],
  ["scroll", "滚动滚轮。dy 正数向上。页面看不完就滚动后再 inspect_ui。", {
    x: { type: "number", required: true },
    y: { type: "number", required: true },
    dy: { type: "number", required: true },
  }],
  ["run_powershell", "在当前用户会话执行 PowerShell。不要用它分析网页源代码。", {
    script: { type: "string", required: true },
    timeout_sec: { type: "number" },
  }],
  ["wait", "等待界面变化，最多 5 秒。", {
    seconds: { type: "number", required: true },
  }],
]

function callDesktop(name, args) {
  const python = process.env.LOCUM_PYTHON || "python"
  return new Promise((resolve, reject) => {
    const child = spawn(python, ["-u", "cli.py", name, JSON.stringify(args || {})], {
      cwd: root,
      windowsHide: true,
    })
    let out = ""
    let err = ""
    child.stdout.setEncoding("utf8")
    child.stderr.setEncoding("utf8")
    child.stdout.on("data", (chunk) => {
      out += chunk
    })
    child.stderr.on("data", (chunk) => {
      err += chunk
    })
    child.on("error", reject)
    child.on("close", (code) => {
      if (!out.trim()) {
        reject(new Error(err.trim() || `Locum 没有返回结果（退出码 ${code}）`))
        return
      }
      try {
        resolve(JSON.parse(out))
      } catch {
        reject(new Error(out.slice(0, 500)))
      }
    })
  })
}

export const name = "locum"
export const inject = ["tools"]

export function apply(ctx) {
  for (const [toolName, description, parameters] of SPECS) {
    ctx.tools.register(defineTool({
      name: toolName,
      description,
      parameters,
      output: {
        schema: { type: "string" },
        render: (_args, value) => [{ type: "text", text: value }],
      },
      async execute(args) {
        const result = await callDesktop(toolName, args)
        return String(result.text || "")
      },
    }))
  }
}
