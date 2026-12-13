# @runtime-os/sdk

TypeScript SDK for RuntimeOS.

## Install

```bash
npm install @runtime-os/sdk
```

## Usage

```typescript
import RuntimeOSClient from '@runtime-os/sdk';

const client = new RuntimeOSClient({
  supabaseUrl: process.env.SUPABASE_URL!,
  supabaseKey: process.env.SUPABASE_SERVICE_KEY!,
});

// Dispatch a task (needs the dispatch_task function from supabase/functions.sql
// and the service role key; returns the pgmq message id)
const { msg_id } = await client.dispatch({
  project_id: 'my-project',
  task: 'Build a FastAPI auth service with JWT',
  tier: 'T2',
  mode: 'PRODUCT',
  shared_context: { environment: 'startup' },
});

// Check sessions
const sessions = await client.getSessions('my-project');
console.log(sessions[0].status); // 'completed'

// Cost summary
const costs = await client.getCostSummary('my-project');
console.log(`Total: $${costs.total_cost_usd}`);
```
