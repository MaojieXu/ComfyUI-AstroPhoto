import { app } from 'comfy:app';
import { initializeFrontend } from './src/main';
import { registerNodeComponents } from './src/node_components';

import { basicNodesBundle } from '../astrophoto_software/basic_nodes/frontend';

const bundles = [basicNodesBundle];
initializeFrontend(app, bundles);
registerNodeComponents(app, bundles);
