import { defineComponent, onScopeDispose, shallowRef } from 'vue';
import { PopoverRoot, PopoverTrigger } from 'reka-ui';
import Button from '@comfyorg/design-system/button/Button';
import PopoverContent from '@comfyorg/design-system/popover/PopoverContent';
import { useI18n } from 'vue-i18n';
import { useIssueNotice } from '../../shared/IssueNotice';
import { fetchMcp, retryMcp, type McpStatus } from '../../api/mcp';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { useStatusPopover } from '../../shared/useStatusPopover';

const clients = ['general', 'Codex', 'Pi', 'DeepSeek Harness', 'OpenCode', 'WorkBuddy'] as const;
type Client = typeof clients[number];
function config(client: Exclude<Client, 'general'>, url: string): string {
  switch (client) {
    case 'Codex': return `[mcp_servers.astrophoto]\nurl = "${url}"`;
    case 'Pi': return JSON.stringify({ mcpServers: { astrophoto: { url } } }, null, 2);
    case 'DeepSeek Harness': return JSON.stringify({ name: '@deepseek-ai/dsh-mcp-client', config: { serverName: 'astrophoto', transport: 'streamable-http', url } }, null, 2);
    case 'OpenCode': return JSON.stringify({ mcp: { servers: { astrophoto: { type: 'remote', url } } } }, null, 2);
    case 'WorkBuddy': return JSON.stringify({ mcpServers: { astrophoto: { type: 'streamableHttp', url } } }, null, 2);
  }
}
export const McpIndicator = defineComponent({
  props: { onStatus: { type: Function, default: undefined } },
  setup(props) {
    const { t } = useI18n();
    const state = shallowRef<McpStatus | null>(null);
    const failed = shallowRef(false);
    const details = useStatusPopover();
    const busy = shallowRef(false);
    const copied = shallowRef(false);
    const copyError = shallowRef(false);
    const client = shallowRef<Client>('general');
    let disposed = false;
    let visible = document.visibilityState !== 'hidden';
    let timer: ReturnType<typeof setTimeout> | undefined;
    let controller: AbortController | undefined;
    async function poll() {
      clearTimeout(timer);
      controller?.abort();
      const current = controller = new AbortController();
      try { state.value = await fetchMcp(current.signal); failed.value = false; props.onStatus?.(state.value); }
      catch { if (!current.signal.aborted) { failed.value = true; props.onStatus?.(null); } }
      finally { if (!disposed && visible && !current.signal.aborted) timer = setTimeout(() => { void poll(); }, 2000); }
    }
    function pause() {
      controller?.abort();
      controller = undefined;
      clearTimeout(timer);
      timer = undefined;
    }
    function visibility() {
      if (document.visibilityState === 'hidden') { visible = false; pause(); }
      else if (!visible) { visible = true; void poll(); }
    }
    function pagehide() { visible = false; pause(); }
    function pageshow() { visible = true; void poll(); }
    document.addEventListener('visibilitychange', visibility);
    window.addEventListener('pagehide', pagehide);
    window.addEventListener('pageshow', pageshow);
    if (visible) void poll();
    onScopeDispose(() => {
      disposed = true;
      controller?.abort();
      clearTimeout(timer);
      document.removeEventListener('visibilitychange', visibility);
      window.removeEventListener('pagehide', pagehide);
      window.removeEventListener('pageshow', pageshow);
    });
    useIssueNotice(() => {
      if (failed.value) return { title: t('mcp.unknown'), retry: poll };
      const error = state.value?.error;
      if (!error) return;
      return { title: t('mcp.title') + ' · ' + error.message,
        details: [error.code, error.code === 'PORT_IN_USE' ? t('mcp.portInUse') : '',
          error.repair_command ? t('mcp.repairHint') + ' ' + error.repair_command : ''].filter(Boolean), retry,
        detailsFirst: true };
    });
    useIssueNotice(() => copyError.value ? { title: t('mcp.copyFailed') } : undefined);
    async function retry() {
      if (busy.value) return;
      busy.value = true;
      try { await retryMcp(); await poll(); } catch { failed.value = true; } finally { busy.value = false; }
    }
    async function copy() {
      if (!state.value?.url) return;
      try { await navigator.clipboard.writeText(prompt()); copied.value = true; copyError.value = false; }
      catch { copied.value = false; copyError.value = true; }
    }
    function prompt() {
      if (client.value === 'general') return t('mcp.generalPrompt', { url: state.value?.url ?? '' });
      return t('mcp.prompt', { client: client.value, url: state.value?.url ?? '', config: config(client.value, state.value?.url ?? '') });
    }
    return () => {
      const status = failed.value || !state.value || ['starting', 'stopping'].includes(state.value.status) ? 'unknown' : state.value.status === 'running' ? 'ready' : 'unavailable';
      const description = t(`mcp.${status}`);
      return <PopoverRoot open={details.open.value} onUpdate:open={details.setOpen}>
        <PopoverTrigger asChild>
          <Button class="ap-native-button ap-status-trigger ap-mcp-trigger" {...{ type: 'button', onPointerenter: details.enter, onPointerleave: details.leave, onFocus: details.focus, onBlur: details.blur, onClick: details.click }} variant="muted-textonly" size="sm" aria-label={t('mcp.details') + ': ' + description}>
            <span>MCP</span>
            <span class={['ap-mcp-dot', `ap-mcp-dot-${status}`]} aria-hidden="true" />
          </Button>
        </PopoverTrigger>
        <PopoverContent class="ap-mcp-detail" side="bottom" align="end" sideOffset={4} onOpenAutoFocus={(event: Event) => event.preventDefault()}
          onEscapeKeyDown={details.escape} onCloseAutoFocus={(event: Event) => details.closeAutoFocus(event, '.ap-mcp-detail')}>
          <div onPointerenter={details.enter} onPointerleave={details.leave} onFocusin={details.focusIn} onFocusout={details.blur}>
          <strong>{t('mcp.title')}</strong>
          {state.value?.url && <div class="ap-mcp-section"><label for="ap-mcp-client">{t('mcp.configuration')}</label>
            <div onPointerdown={details.pin} onKeydown={(event: KeyboardEvent) => {
              if (['Enter', ' ', 'ArrowDown', 'ArrowUp'].includes(event.key)) details.pin();
            }}>
              <ComfySingleSelect id="ap-mcp-client" label={t('mcp.configuration')} value={client.value}
                options={clients.map(name => ({ value: name, label: name === 'general' ? t('mcp.general') : name }))}
                onChange={(value: string) => { client.value = value as Client; copied.value = false; }} />
            </div>
            <Button {...{ type: 'button', onClick: () => { void copy(); } }} variant="secondary" size="sm">{t(copied.value ? 'mcp.copied' : 'mcp.copy')}</Button>
          </div>}
          </div>
        </PopoverContent>
      </PopoverRoot>;
    };
  },
});
