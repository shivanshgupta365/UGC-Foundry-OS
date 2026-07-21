import {NextRequest, NextResponse} from 'next/server';

export const dynamic = 'force-dynamic';

const apiOrigin = process.env.API_ORIGIN ?? 'http://127.0.0.1:8000';

async function proxy(request: NextRequest, context: {params: Promise<{path: string[]}>}) {
  const {path} = await context.params;
  const destination = new URL(`/api/${path.join('/')}`, apiOrigin);
  destination.search = request.nextUrl.search;

  const headers = new Headers(request.headers);
  headers.delete('host');
  headers.delete('content-length');
  const nonce = process.env.API_BEARER_NONCE;
  if (nonce) headers.set('X-UGC-Foundry-Nonce', nonce);

  const hasBody = !['GET', 'HEAD'].includes(request.method);
  const upstream = await fetch(destination, {
    method: request.method,
    headers,
    body: hasBody ? await request.arrayBuffer() : undefined,
    cache: 'no-store',
    redirect: 'manual',
  });

  const responseHeaders = new Headers(upstream.headers);
  responseHeaders.delete('content-encoding');
  responseHeaders.delete('content-length');
  return new NextResponse(upstream.body, {
    status: upstream.status,
    statusText: upstream.statusText,
    headers: responseHeaders,
  });
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
export const OPTIONS = proxy;
