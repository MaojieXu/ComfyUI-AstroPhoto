import { defineComponent, onScopeDispose, shallowRef } from 'vue';
import { PopoverRoot, PopoverTrigger } from 'reka-ui';
import Button from '@comfyorg/design-system/button/Button';
import PopoverContent from '@comfyorg/design-system/popover/PopoverContent';
import { useI18n } from 'vue-i18n';
import { fetchMcp, retryMcp, type McpStatus } from '../../api/mcp';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { useStatusPopover } from '../../shared/useStatusPopover';

const clients = ['Codex', 'Pi', 'DeepSeek Harness', 'OpenCode', 'WorkBuddy'] as const;
type Client = typeof clients[number];
function config(client: Client, url: string): string {
  switch (client) {
    case 'Codex': return `[mcp_servers.astrophoto]\nurl = "${url}"`;
    case 'Pi': return JSON.stringify({ mcpServers: { astrophoto: { url } } }, null, 2);
    case 'DeepSeek Harness': return JSON.stringify({ name: '@deepseek-ai/dsh-mcp-client', config: { serverName: 'astrophoto', transport: 'streamable-http', url } }, null, 2);
    case 'OpenCode': return JSON.stringify({ mcp: { servers: { astrophoto: { type: 'remote', url } } } }, null, 2);
    case 'WorkBuddy': return JSON.stringify({ mcpServers: { astrophoto: { type: 'streamableHttp', url } } }, null, 2);
  }
}
export const McpIndicator = defineComponent({
  props: { storageStatus: { type: String, default: '' } },
  setup(props) {
    const { t } = useI18n();
    const state = shallowRef<McpStatus | null>(null);
    const failed = shallowRef(false);
    const details = useStatusPopover();
    const busy = shallowRef(false);
    const copied = shallowRef(false);
    const copyError = shallowRef(false);
    const repairCopied = shallowRef(false);
    const client = shallowRef<Client>('Codex');
    let disposed = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let controller: AbortController | undefined;
    async function poll() {
      clearTimeout(timer);
      controller?.abort();
      const current = controller = new AbortController();
      try { state.value = await fetchMcp(current.signal); failed.value = false; }
      catch { if (!current.signal.aborted) failed.value = true; }
      finally { if (!disposed && !current.signal.aborted) timer = setTimeout(() => { void poll(); }, 2000); }
    }
    void poll();
    onScopeDispose(() => { disposed = true; controller?.abort(); clearTimeout(timer); });
    async function retry() {
      if (busy.value) return;
      busy.value = true;
      try { await retryMcp(); await poll(); } catch { failed.value = true; } finally { busy.value = false; }
    }
    async function copy() {
      if (!state.value?.url) return;
      try { await navigator.clipboard.writeText(config(client.value, state.value.url)); copied.value = true; copyError.value = false; }
      catch { copied.value = false; copyError.value = true; }
    }
    async function copyRepair() {
      const command = state.value?.error?.repair_command;
      if (!command) return;
      try { await navigator.clipboard.writeText(command); repairCopied.value = true; copyError.value = false; }
      catch { repairCopied.value = false; copyError.value = true; }
    }
    return () => {
      const status = failed.value || !state.value || ['starting', 'stopping'].includes(state.value.status) ? 'unknown' : state.value.status === 'running' ? 'ready' : 'unavailable';
      const description = t(`mcp.${status}`);
      return <PopoverRoot open={details.open.value} onUpdate:open={details.setOpen}>
        <PopoverTrigger asChild>
          <Button class="ap-mcp-trigger" {...{ type: 'button', onPointerenter: details.enter, onPointerleave: details.leave, onFocus: details.focus, onBlur: details.blur, onClick: details.click }} variant="muted-textonly" size="icon" aria-label={t('mcp.details') + ': ' + description}>
            <span class={['ap-mcp-dot', `ap-mcp-dot-${status}`]} aria-hidden="true" />
          </Button>
        </PopoverTrigger>
        <PopoverContent class="ap-mcp-detail" side="bottom" align="end" sideOffset={4} onOpenAutoFocus={(event: Event) => event.preventDefault()}
          onEscapeKeyDown={details.escape} onCloseAutoFocus={(event: Event) => details.closeAutoFocus(event, '.ap-mcp-detail')}>
          <div onPointerenter={details.enter} onPointerleave={details.leave} onFocusin={details.focusIn} onFocusout={details.blur}>
          <strong>{t('mcp.title')}</strong><p role="status">{description}</p>
          {state.value?.status === 'running' && props.storageStatus !== 'ready' && <p>{t(props.storageStatus === 'opening' ? 'mcp.storageOpening' : props.storageStatus === 'waiting_retry' || props.storageStatus === 'waiting_user' ? 'mcp.storageNeedsAttention' : 'mcp.storageNotReady')}</p>}
          {state.value?.error && <p role="alert">{state.value.error.message} ({state.value.error.code})</p>}
          {state.value?.error?.code === 'PORT_IN_USE' && <p>{t('mcp.portInUse')}</p>}
          {state.value?.error?.repair_command && <div><p>{t('mcp.repairHint')}</p><pre>{state.value.error.repair_command}</pre>
            <Button {...{ type: 'button', onClick: () => { void copyRepair(); } }} variant="secondary" size="sm">{t(repairCopied.value ? 'mcp.copied' : 'mcp.copyRepair')}</Button>
            {copyError.value && <p role="alert">{t('mcp.copyFailed')}</p>}
          </div>}
          {status === 'unavailable' && <Button {...{ type: 'button', onClick: () => { void retry(); } }} variant="secondary" size="sm" disabled={busy.value}>{t('actions.retry')}</Button>}
          <div class="ap-mcp-section"><strong>{t('mcp.connections')}</strong>
            {!state.value?.connections.length ? <p>{t('mcp.noConnections')}</p> : <ul>{state.value.connections.map(item => <li key={item.id}>{item.role || t('mcp.unknownAgent')} · {!failed.value && item.operation ? item.operation : t(!failed.value && item.state === 'connected' ? 'mcp.connected' : 'mcp.unknown')}</li>)}</ul>}
          </div>
          {state.value?.url && <div class="ap-mcp-section"><label for="ap-mcp-client">{t('mcp.configuration')}</label>
            <ComfySingleSelect id="ap-mcp-client" label={t('mcp.configuration')} value={client.value}
              options={clients.map(name => ({ value: name, label: name }))}
              onChange={(value: string) => { client.value = value as Client; copied.value = false; }} />
            <pre>{config(client.value, state.value.url)}</pre>
            <p>{t('mcp.configHint')}</p>
            <p>{t('mcp.uninstallHint')}</p>
            <Button {...{ type: 'button', onClick: () => { void copy(); } }} variant="secondary" size="sm">{t(copied.value ? 'mcp.copied' : 'mcp.copy')}</Button>
            {copyError.value && <p role="alert">{t('mcp.copyFailed')}</p>}
          </div>}
          </div>
        </PopoverContent>
      </PopoverRoot>;
    };
  },
});
