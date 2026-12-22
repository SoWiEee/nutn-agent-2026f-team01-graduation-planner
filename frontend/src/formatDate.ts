const format = (value: string, options: Intl.DateTimeFormatOptions) =>
  Number.isNaN(Date.parse(value))
    ? "更新日期待確認"
    : new Intl.DateTimeFormat("zh-TW", { timeZone: "Asia/Taipei", ...options }).format(
        new Date(value),
      );

/** The day something changed, in Taipei time: 2026年12月22日. */
export const formatDay = (value: string) => format(value, { dateStyle: "long" });

/** The day and time, on a 24-hour clock so every row has the same width. */
export const formatDate = (value: string) =>
  `${formatDay(value)}${
    Number.isNaN(Date.parse(value))
      ? ""
      : ` ${format(value, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" })}`
  }`;

/** Month, day and time for tight places such as a menu row: 12/22 14:03. */
export const formatShort = (value: string) =>
  format(value, {
    month: "numeric",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  });
