import { app } from 'comfy:app';
import { initializeFrontend } from './src/main';
import { sirilBundle } from '../astrophoto_software/siril/frontend';
import { registerNodeComponents } from './src/node_components';

initializeFrontend(app, [sirilBundle]);
registerNodeComponents(app, [sirilBundle]);
