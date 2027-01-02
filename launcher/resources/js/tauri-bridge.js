(() => {
  const tauri = window.__TAURI__;
  if (!tauri?.core?.invoke) throw new Error("Nie znaleziono backendu Tauri.");

  const invoke = (command, args = {}) => tauri.core.invoke(command, args);
  const listeners = new Map();
  const toBytes = (value) => Array.from(value instanceof ArrayBuffer ? new Uint8Array(value) : value);

  window.LAUNCHER_DIR = "";
  window.LAUNCHER_OS = "Windows";
  window.LauncherNative = {
    init() {},
    filesystem: {
      getStats: (path) => invoke("fs_stats", { path }).then((value) => ({ ...value, isDirectory: value.is_directory })),
      readFile: (path, range = {}) => invoke("fs_read_text", { path, pos: range.pos, size: range.size }),
      readBinaryFile: async (path) => new Uint8Array(await invoke("fs_read_binary", { path })),
      writeFile: (path, contents) => invoke("fs_write_text", { path, contents }),
      writeBinaryFile: (path, contents) => invoke("fs_write_binary", { path, contents: toBytes(contents) }),
      readDirectory: (path) => invoke("fs_read_directory", { path }),
      createDirectory: (path) => invoke("fs_create_directory", { path }),
      remove: (path) => invoke("fs_remove", { path }),
      copy: (source, destination, options = {}) => invoke("fs_copy", { source, destination, recursive: Boolean(options.recursive) }),
      getAbsolutePath: (path) => invoke("fs_absolute", { path }),
    },
    storage: {
      getData: async (key) => {
        const value = await invoke("storage_get", { key });
        return value == null ? "" : String(value);
      },
      setData: (key, value) => invoke("storage_set", { key, value }),
    },
    os: {
      showFolderDialog: (title, options = {}) => invoke("pick_game_folder", { title, defaultPath: options.defaultPath }),
      open: (url) => invoke("open_url", { url }),
      stagePayload: (sourceDir, gameDir, payload) => invoke("stage_payload", { sourceDir, gameDir, payload }),
      validateGameDir: (gameDir, launcherDir, manifest) => invoke("validate_game_dir", { gameDir, launcherDir, manifest }),
      installNativeRuntime: (gameDir, sourceRoot) => invoke("install_native_runtime", { gameDir, sourceRoot }),
      restoreNativeRuntime: (gameDir) => invoke("restore_native_runtime", { gameDir }),
      readVoiceSettings: () => invoke("read_voice_settings"),
      writeVoiceSettings: (settings) => invoke("write_voice_settings", { settings }),
      runWeiDU: (executable, args, cwd) => invoke("run_weidu", { executable, args, cwd }),
      showMessageBox: (title, message) => invoke("show_message", { title, message }),
    },
    window: {
      minimize: () => tauri.window.getCurrentWindow().minimize(),
      toggleMaximize: () => tauri.window.getCurrentWindow().toggleMaximize(),
      startResizeDragging: (direction) => tauri.window.getCurrentWindow().startResizeDragging(direction),
      setDraggableRegion: async (selector, options = {}) => {
        const region = document.getElementById(selector) || document.querySelector(selector);
        if (!region) return;
        const excluded = Array.isArray(options.exclude) ? options.exclude : [];
        region.addEventListener("mousedown", (event) => {
          if (event.button !== 0) return;
          const target = event.target;
          if (target?.closest?.("button, a, input, select, textarea, [role=button]")) return;
          if (excluded.some((element) => element === target || element?.contains?.(target))) return;
          const dragging = tauri.window.getCurrentWindow().startDragging();
          dragging?.catch?.(() => {});
        });
      },
      onCloseRequested: (handler) => tauri.window.getCurrentWindow().onCloseRequested(handler),
    },
    app: {
      exit: () => invoke("exit_app"),
      getPath: () => invoke("launcher_dir"),
    },
    events: {
      on: async (name, handler) => {
        if (name === "windowClose") {
          const unlisten = await tauri.window.getCurrentWindow().onCloseRequested((event) => {
            event.preventDefault();
            handler(event);
          });
          listeners.set(handler, unlisten);
          return;
        }
        const unlisten = await tauri.event.listen(name, (event) => handler({ detail: event.payload }));
        listeners.set(handler, unlisten);
      },
      off: async (_name, handler) => {
        const unlisten = listeners.get(handler);
        if (unlisten) unlisten();
        listeners.delete(handler);
      },
    },
  };
})();
