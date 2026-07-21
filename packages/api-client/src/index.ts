import createClient from 'openapi-fetch';
import type {paths} from './generated';

export const createFoundryClient = (baseUrl = 'http://127.0.0.1:8000') =>
  createClient<paths>({baseUrl});

export type {components, operations, paths} from './generated';
