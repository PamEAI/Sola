import { ref, onMounted, onUnmounted } from 'vue';
import { io, Socket } from 'socket.io-client';

const socket = ref<Socket | null>(null);
const isConnected = ref(false);
const connectionError = ref<string | null>(null);

export function useWebSocket() {
  const connect = (url: string = '') => {
    if (socket.value?.connected) return;

    // 部署后前端通过 Nginx 代理访问后端，Socket.IO 应连接当前页面 origin；
    // 本地开发可传入 http://localhost:9553 直接连后端。
    const targetUrl = url || window.location.origin;
    socket.value = io(targetUrl, {
      transports: ['websocket', 'polling'],
      reconnection: true,
      reconnectionAttempts: 5,
      reconnectionDelay: 1000,
    });

    socket.value.on('connect', () => {
      isConnected.value = true;
      connectionError.value = null;
      console.log('[Socket.IO] Connected');
    });

    socket.value.on('disconnect', (reason) => {
      isConnected.value = false;
      console.log('[Socket.IO] Disconnected:', reason);
    });

    socket.value.on('connect_error', (err) => {
      connectionError.value = err.message;
      console.error('[Socket.IO] Connection error:', err.message);
    });
  };

  const disconnect = () => {
    socket.value?.disconnect();
    socket.value = null;
    isConnected.value = false;
  };

  const subscribeTask = (taskId: string, onProgress?: (data: any) => void, onComplete?: (data: any) => void, onFailed?: (data: any) => void) => {
    if (!socket.value?.connected) return;

    socket.value.emit('subscribe:task', { taskId });

    if (onProgress) {
      socket.value.on('task:progress', (data: any) => {
        if (data.taskId === taskId) onProgress(data);
      });
    }

    if (onComplete) {
      socket.value.on('task:complete', (data: any) => {
        if (data.taskId === taskId) onComplete(data);
      });
    }

    if (onFailed) {
      socket.value.on('task:failed', (data: any) => {
        if (data.taskId === taskId) onFailed(data);
      });
    }

    return () => {
      socket.value?.emit('unsubscribe:task', { taskId });
    };
  };

  const subscribeNotifications = (onNotification?: (data: any) => void) => {
    if (!socket.value?.connected) return;

    socket.value.emit('subscribe:notifications');

    if (onNotification) {
      socket.value.on('notification', onNotification);
    }

    return () => {
      socket.value?.off('notification', onNotification);
    };
  };

  const subscribeSystem = (onGPUUpdate?: (data: any) => void) => {
    if (!socket.value?.connected) return;

    socket.value.emit('subscribe:system');

    if (onGPUUpdate) {
      socket.value.on('system:gpu', onGPUUpdate);
    }

    return () => {
      socket.value?.off('system:gpu', onGPUUpdate);
    };
  };

  onMounted(() => {
    // Auto-connect if not already connected
    if (!socket.value) {
      connect();
    }
  });

  onUnmounted(() => {
    // Don't disconnect on unmount to keep connection across components
  });

  return {
    socket,
    isConnected,
    connectionError,
    connect,
    disconnect,
    subscribeTask,
    subscribeNotifications,
    subscribeSystem,
  };
}

export { socket };
