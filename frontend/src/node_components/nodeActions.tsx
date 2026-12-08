import type { ComfyApp } from '@/host/comfy';
import { notifyHost } from '@/host/notify';
import { runFileNode } from '@/host/runFileNode';
import { watchLocale } from '@/host/locale';
import en from '@/i18n/locales/en/sidebar.json';
import zh from '@/i18n/locales/zh/sidebar.json';

type Node = Parameters<NonNullable<Parameters<ComfyApp['registerExtension']>[0]['nodeCreated']>>[0];

export function mountCopyAction(host: ComfyApp, node: Node) {
  let locale: 'zh' | 'en' = 'en';
  const button = node.addWidget('button', 'Start copying', undefined, () => {
    if (host.canvas?.read_only || host.canvas?.selectOnly) return;
    void runFileNode(host, node).catch(error => {
      const missing = error instanceof Error && error.message === 'SOURCE_UNAVAILABLE';
      notifyHost('error', locale === 'zh'
        ? (missing ? '没有可用的上游文件或文件夹，无法启动复制' : '无法启动复制')
        : (missing ? 'No upstream file or folder is available' : 'Could not start copying'));
    });
  });
  button.serialize = false;
  const labelInput = (input: { name: string; label?: string; localized_name?: string }) => {
    const match = /^(files\.file|folders\.folder)(\d+)$/.exec(input.name);
    if (!match) return;
    const copy = (locale === 'zh' ? zh : en).fits;
    const label = match[1] === 'files.file' ? copy.collectFilePort : copy.collectFolderPort;
    input.label = input.localized_name = label.replace('{index}', String(Number(match[2]) + 1));
  };
  const refreshLabels = () => {
    button.name = locale === 'zh' ? '开始复制' : 'Start copying';
    for (const input of node.inputs ?? []) labelInput(input);
    node.setDirtyCanvas(true, true);
  };
  const added = node.onInputAdded;
  node.onInputAdded = function (input) {
    added?.call(this, input);
    labelInput(input);
    refreshLabels();
  };
  const configured = node.onConfigure;
  node.onConfigure = function (data) {
    configured?.call(this, data);
    refreshLabels();
  };
  const afterConfigure = node.onAfterGraphConfigured;
  node.onAfterGraphConfigured = function () {
    afterConfigure?.call(this);
    refreshLabels();
  };
  const connections = node.onConnectionsChange;
  node.onConnectionsChange = function (...args) {
    connections?.apply(this, args);
    refreshLabels();
  };
  const stopLocale = watchLocale(host, document.documentElement, value => { locale = value; refreshLabels(); });
  const removed = node.onRemoved;
  node.onRemoved = function () {
    stopLocale();
    removed?.call(this);
  };
}
