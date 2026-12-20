export function download(content: string, type: string, name: string) {
  const url = URL.createObjectURL(new Blob([content], { type }));
  const link = document.createElement("a");
  link.href = url;
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function downloadNotes(title: string, lines: string[]) {
  download([title, "", ...lines].join("\n"), "text/plain;charset=utf-8", title + ".txt");
}
