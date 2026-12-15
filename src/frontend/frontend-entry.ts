import { app } from 'comfy:app';
import { initializeFrontend } from './src/main';
import { registerNodeComponents } from './src/node_components';

initializeFrontend(app, []);
registerNodeComponents(app, []);
