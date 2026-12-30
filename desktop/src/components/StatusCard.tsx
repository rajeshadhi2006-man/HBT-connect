import type { LucideIcon } from "lucide-react";

interface StatusCardProps {
  title: string;
  value: string;
  subtitle: string;
  icon: LucideIcon;
  tone?: "green" | "cyan" | "warning" | "danger" | "neutral";
  monospaceValue?: boolean;
}

export function StatusCard({
  title,
  value,
  subtitle,
  icon: Icon,
  tone = "neutral",
  monospaceValue = false,
}: StatusCardProps) {
  const dotColor: Record<NonNullable<StatusCardProps["tone"]>, string> = {
    green: "bg-soc-green",
    cyan: "bg-soc-cyan",
    warning: "bg-soc-warning",
    danger: "bg-soc-danger",
    neutral: "bg-soc-muted",
  };

  const valueColor: Record<NonNullable<StatusCardProps["tone"]>, string> = {
    green: "text-soc-green",
    cyan: "text-soc-cyan",
    warning: "text-soc-warning",
    danger: "text-soc-danger",
    neutral: "text-soc-text",
  };

  return (
    <div className="rounded-lg border border-soc-border bg-soc-card p-4 transition-colors hover:border-gray-700">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium uppercase tracking-wider text-soc-muted">
          {title}
        </span>
        <div className="flex items-center gap-2">
          <span className={`h-2 w-2 rounded-full ${dotColor[tone]}`} />
          <Icon className="h-4 w-4 text-soc-muted" />
        </div>
      </div>

      <div
        className={`mt-2.5 truncate text-lg font-semibold ${valueColor[tone]} ${
          monospaceValue ? "font-mono" : "font-heading"
        }`}
        title={value}
      >
        {value}
      </div>

      <div className="mt-1 truncate font-mono text-xs text-soc-muted" title={subtitle}>
        {subtitle}
      </div>
    </div>
  );
}
