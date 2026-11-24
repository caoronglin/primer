import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Copy, Eye } from "lucide-react"

/**
 * 序列文本预览 —— 与门户「代码预览」同一视觉语言（等宽 + 行号 + 语言标识）。
 *
 * primer3 的输入是 FASTA/文本序列，用户在粘贴或上传后往往需要确认换行、
 * 序列名与碱基行是否被正确解析。预览只读，不改输入。
 */
export default function SequencePreview({ text, language = "FASTA", maxHeight = 320 }) {
  const [copied, setCopied] = useState(false)
  const lines = (text ?? "").split("\n")

  const copy = async () => {
    try {
      await navigator.clipboard?.writeText(text ?? "")
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      /* 剪贴板不可用时静默忽略 */
    }
  }

  if (!text) return null

  return (
    <div
      style={{
        border: "1px solid var(--border, #e5e7eb)",
        borderRadius: 8,
        overflow: "hidden",
      }}
    >
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 8,
          padding: "6px 10px",
          fontSize: 12,
          color: "var(--muted-foreground, #6b7280)",
          borderBottom: "1px solid var(--border, #e5e7eb)",
        }}
      >
        <span>
          {language} · {lines.length} 行
        </span>
        <Button type="button" variant="ghost" size="sm" onClick={copy}>
          <Copy aria-hidden="true" /> {copied ? "已复制" : "复制"}
        </Button>
      </div>
      <pre
        style={{
          margin: 0,
          maxHeight,
          overflow: "auto",
          padding: 12,
          fontSize: 12,
          lineHeight: 1.6,
          fontFamily: "ui-monospace, SFMono-Regular, Menlo, monospace",
        }}
      >
        {lines.map((line, i) => (
          <div key={i} style={{ display: "flex", gap: 12 }}>
            <span
              style={{
                minWidth: 34,
                textAlign: "right",
                userSelect: "none",
                color: "var(--muted-foreground, #9ca3af)",
              }}
            >
              {i + 1}
            </span>
            <span style={{ whiteSpace: "pre" }}>{line || " "}</span>
          </div>
        ))}
      </pre>
    </div>
  )
}

export { Eye }
