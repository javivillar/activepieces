import Redis from 'ioredis'
import type { RedisMemoryServer } from 'redis-memory-server'

let redisMemoryServer: RedisMemoryServer | null = null

export async function createMemoryRedisConnection(): Promise<Redis> {
    const memoryServer = await getOrCreateRedisMemoryServer()
    const host = await memoryServer.getHost()
    const port = await memoryServer.getPort()
    const client = new Redis({
        maxRetriesPerRequest: null,
        host,
        port,
    })
    return client
}

async function getOrCreateRedisMemoryServer(): Promise<RedisMemoryServer> {
    if (redisMemoryServer) {
        return redisMemoryServer
    }
    // loaded only when used: the hardened image has no redis-memory-server (it compiles Redis)
    const { RedisMemoryServer: Server } = await import('redis-memory-server')
    redisMemoryServer = new Server()
    return redisMemoryServer
}
