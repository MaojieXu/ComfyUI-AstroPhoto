import { defineComponent, onScopeDispose, shallowRef } from 'vue';
import { PopoverRoot, PopoverTrigger } from 'reka-ui';
import Button from '@comfyorg/design-system/button/Button';
import PopoverContent from '@comfyorg/design-system/popover/PopoverContent';
import { useI18n } from 'vue-i18n';
import { useIssueNotice } from '../../shared/IssueNotice';
import { fetchMcp, retryMcp, type McpStatus } from '../../api/mcp';
import { ComfySingleSelect } from '../../shared/ComfySingleSelect';
import { useStatusPopover } from '../../shared/useStatusPopover';
import { errorText } from '../../i18n/errorText';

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
  setup() {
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
      try { state.value = await fetchMcp(current.signal); failed.value = false; }
      catch { if (!current.signal.aborted) { failed.value = true; } }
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
      if (failed.value) return { title: t('mcp.statusFailed'), retry: poll, area: 'mcp' } as const;
      const error = state.value?.error;
      if (!error) return;
      const description = errorText(t, error.code);
      return { title: t('mcp.unavailable'), description, code: error.code, area: 'mcp' as const,
        details: [description, error.code, error.message,
          error.repair_command ? t('mcp.repairHint') + ' ' + error.repair_command : ''].filter(Boolean), retry,
        detailsFirst: true };
    });
    useIssueNotice(() => copyError.value ? { title: t('mcp.copyFailed'), area: 'mcp' } as const : undefined);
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
      return <PopoverRoot open={details.open.value} onUpdate:open={details.setOpen}>
        <PopoverTrigger asChild>
          <Button class="ap-status-trigger ap-mcp-trigger" {...{ type: 'button', onPointerenter: details.enter, onPointerleave: details.leave, onFocus: details.focus, onBlur: details.blur, onClick: details.click }} variant="secondary" size="sm" aria-label={t('mcp.connectAI')}>
            <span>{t('mcp.connectAI')}</span>
          </Button>
        </PopoverTrigger>
        <PopoverContent class="ap-mcp-detail" side="bottom" align="end" sideOffset={4} onOpenAutoFocus={(event: Event) => event.preventDefault()}
          onEscapeKeyDown={details.escape} onCloseAutoFocus={(event: Event) => details.closeAutoFocus(event, '.ap-mcp-detail')}>
          <div onPointerenter={details.enter} onPointerleave={details.leave} onFocusin={details.focusIn} onFocusout={details.blur}>
          <strong>{t('mcp.connectAI')}</strong>
          <div>{t('mcp.connectDescription')}</div>
          <div class="ap-mcp-section">
            <span>{t('mcp.registeredAgents')}</span>
            {!state.value || failed.value || state.value.status !== 'running' ? <span>{t('mcp.unknown')}</span>
              : state.value.registrations.length ? state.value.registrations.map((role, index) => <span class="ap-mcp-role" key={index}>{role || t('mcp.unknownAgent')}</span>)
                : !state.value.unassociated_registration && <span>{t('mcp.notRegistered')}</span>}
            {state.value?.status === 'running' && !failed.value && state.value.unassociated_registration && <span>{t('mcp.registrationUnknown')}</span>}
          </div>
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
