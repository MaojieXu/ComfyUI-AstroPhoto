import { app } from 'comfy:app';
import { initializeFrontend } from '../frontend/src/main';
import { sirilBundle } from './siril/frontend';
import { registerNodeComponents } from './node_components/frontend';
import { registerCoreNodes } from './core/frontend';

initializeFrontend(app, [sirilBundle]);
registerNodeComponents(app);
registerCoreNodes(app);
