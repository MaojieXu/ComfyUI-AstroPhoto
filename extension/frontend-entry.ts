import { app } from 'comfy:app';
import { initializeFrontend } from '../frontend/src/main';
import { sirilBundle } from './siril/frontend';
import { registerNodeComponents } from '../frontend/src/node_components';

initializeFrontend(app, [sirilBundle]);
registerNodeComponents(app);
