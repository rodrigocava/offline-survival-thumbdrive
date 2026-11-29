// Offline assistant hub for the São Paulo emergency drive.
//
// One process that:
//   • starts the AI engine (llama-server), the library (kiwix-serve) and the route planner
//     (GraphHopper) if they aren't already running, and stops them again on exit;
//   • serves the assistant web page (ai/ui) at http://localhost:8765;
//   • proxies /llm/*, /kiwix/*, /gh/* to those services, so the page can use them
//     (browsers block cross-site calls, and kiwix-serve sends no CORS headers);
//   • serves the services/bairros/streets data file at /data/services.json.
//
// Only uses the JDK (java.net.http + com.sun.net.httpserver); runs on the Java 21 that is
// already on the drive for the route planner.  Build:  javac --release 21 -d out Assistant.java
import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.lang.management.ManagementFactory;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.net.URI;
import java.net.URLDecoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.Executors;

public class Assistant {
    static final int UI_PORT = 8765, LLM_PORT = 8081, KIWIX_PORT = 8090, GH_PORT = 8989;
    static Path root;                       // .../SaoPauloOffline
    static String plat;                     // macos-arm64, macos-x64, linux-x64, linux-arm64, windows-x64
    static boolean windows;
    static final List<Process> children = new ArrayList<>();
    static volatile Process llm;
    static volatile String currentSize = "";
    static volatile String llmState = "starting";   // starting | loading | ready | missing | error
    static volatile String llmError = "";
    static volatile boolean startedLibrary, startedRoutes;
    static final HttpClient http = HttpClient.newBuilder().connectTimeout(Duration.ofSeconds(3))
            .version(HttpClient.Version.HTTP_1_1).build();

    public static void main(String[] args) throws Exception {
        String wantSize = null;
        boolean noStart = false;
        for (int i = 0; i < args.length; i++) {
            switch (args[i]) {
                case "--root" -> root = Path.of(args[++i]).toAbsolutePath().normalize();
                case "--model" -> wantSize = args[++i];
                case "--no-start" -> noStart = true;   // only serve the page / proxy (testing)
                default -> { }
            }
        }
        if (root == null) {
            Path jar = Path.of(Assistant.class.getProtectionDomain().getCodeSource().getLocation().toURI());
            root = jar.getParent().getParent();      // ai/assistant.jar → SaoPauloOffline
        }
        plat = platform();
        windows = plat.startsWith("windows");
        Files.createDirectories(root.resolve("ai/logs"));
        Runtime.getRuntime().addShutdownHook(new Thread(Assistant::stopAll));

        HttpServer server = HttpServer.create(new InetSocketAddress("127.0.0.1", UI_PORT), 64);
        server.setExecutor(Executors.newCachedThreadPool());
        server.createContext("/", Assistant::handle);
        server.start();
        log("Assistant page: http://localhost:" + UI_PORT + "   (root: " + root + ", " + plat + ", RAM " + ramGb() + " GB)");

        if (!noStart) {
            new Thread(Assistant::startLibrary).start();
            new Thread(Assistant::startRoutes).start();
            String size = wantSize != null ? wantSize : defaultSize();
            startModel(size);
        } else {
            llmState = isUp(LLM_PORT) ? "ready" : "missing";
        }
    }

    // ------------------------------------------------------------------ services
    static String platform() {
        String os = System.getProperty("os.name").toLowerCase(Locale.ROOT);
        String arch = System.getProperty("os.arch").toLowerCase(Locale.ROOT);
        boolean arm = arch.contains("aarch64") || arch.contains("arm");
        if (os.contains("mac")) return arm ? "macos-arm64" : "macos-x64";
        if (os.contains("win")) return arm ? "windows-arm64" : "windows-x64";
        return arm ? "linux-arm64" : "linux-x64";
    }

    static long ramGb() {
        try {
            var os = (com.sun.management.OperatingSystemMXBean) ManagementFactory.getOperatingSystemMXBean();
            return Math.round(os.getTotalMemorySize() / 1e9);
        } catch (Throwable t) {
            return 0;
        }
    }

    static boolean isUp(int port) {
        try (Socket s = new Socket()) {
            s.connect(new InetSocketAddress("127.0.0.1", port), 300);
            return true;
        } catch (IOException e) {
            return false;
        }
    }

    static Process launch(List<String> cmd, Path dir, String logName) throws IOException {
        File exe = new File(cmd.get(0));
        if (exe.isFile() && !exe.canExecute()) exe.setExecutable(true);
        ProcessBuilder pb = new ProcessBuilder(cmd).directory(dir.toFile()).redirectErrorStream(true)
                .redirectOutput(root.resolve("ai/logs/" + logName).toFile());
        Process p = pb.start();
        synchronized (children) { children.add(p); }
        return p;
    }

    static void startLibrary() {
        try {
            if (isUp(KIWIX_PORT)) { log("Library already running"); return; }
            String dir = switch (plat) {
                case "macos-arm64" -> Files.exists(root.resolve("library/readers/macos-arm64")) ? "macos-arm64" : "macos-x86_64";
                case "macos-x64" -> "macos-x86_64";
                case "linux-arm64" -> "linux-aarch64";
                case "linux-x64" -> "linux-x86_64";
                default -> "windows";
            };
            Path bin = root.resolve("library/readers/" + dir + "/kiwix-serve" + (windows ? ".exe" : ""));
            List<Path> zims = list(root.resolve("library/zims"), ".zim");
            if (!Files.exists(bin) || zims.isEmpty()) { log("Library not installed - skipping"); return; }
            List<String> cmd = new ArrayList<>(List.of(bin.toString(), "--address=127.0.0.1", "--port=" + KIWIX_PORT));
            for (Path z : zims) cmd.add(z.toString());
            launch(cmd, root.resolve("library"), "library.log");
            startedLibrary = true;
            log("Library starting (" + zims.size() + " books)");
        } catch (Exception e) {
            log("Library failed: " + e);
        }
    }

    static void startRoutes() {
        try {
            if (isUp(GH_PORT)) { log("Route planner already running"); return; }
            Path dir = root.resolve("routing");
            if (!Files.exists(dir.resolve("graphhopper-web.jar")) || !Files.exists(dir.resolve("graph-cache"))) {
                log("Route planner not installed - skipping");
                return;
            }
            long graphMb = 0;
            try (var s = Files.walk(dir.resolve("graph-cache"))) {
                graphMb = s.filter(Files::isRegularFile).mapToLong(p -> p.toFile().length()).sum() / 1_048_576;
            }
            long heap = graphMb * 3 / 2 + 1024;
            String java = Path.of(System.getProperty("java.home"), "bin", windows ? "java.exe" : "java").toString();
            launch(List.of(java, "-Xmx" + heap + "m", "-jar", "graphhopper-web.jar", "server", "config.yml"), dir, "routes.log");
            startedRoutes = true;
            log("Route planner starting (" + heap + " MB)");
        } catch (Exception e) {
            log("Route planner failed: " + e);
        }
    }

    static Map<String, Path> models() {
        Map<String, Path> m = new LinkedHashMap<>();
        Path dir = root.resolve("ai/models");
        for (String size : List.of("small", "medium")) {
            try {
                Path cur = dir.resolve(size + ".current");
                if (Files.exists(cur)) {
                    Path f = dir.resolve(Files.readString(cur).trim());
                    if (Files.exists(f)) m.put(size, f);
                }
            } catch (IOException ignored) { }
        }
        if (m.isEmpty()) {   // fall back: smallest = small, largest = medium
            List<Path> all = list(dir, ".gguf");
            all.removeIf(p -> p.getFileName().toString().startsWith("mmproj"));
            all.sort(Comparator.comparingLong(p -> p.toFile().length()));
            if (!all.isEmpty()) m.put("small", all.get(0));
            if (all.size() > 1) m.put("medium", all.get(all.size() - 1));
        }
        return m;
    }

    static String defaultSize() {
        Map<String, Path> m = models();
        if (m.containsKey("medium") && (ramGb() >= 15 || !m.containsKey("small"))) return "medium";
        return "small";
    }

    static synchronized void startModel(String size) {
        stopModel();
        Map<String, Path> m = models();
        Path model = m.getOrDefault(size, m.values().stream().findFirst().orElse(null));
        if (model == null) { llmState = "missing"; llmError = "No model in ai/models"; return; }
        currentSize = m.entrySet().stream().filter(e -> e.getValue().equals(model)).map(Map.Entry::getKey).findFirst().orElse(size);
        Path bin = root.resolve("ai/engine/" + plat + "/llama-server" + (windows ? ".exe" : ""));
        if (!Files.exists(bin)) { llmState = "missing"; llmError = "No AI engine for " + plat; return; }
        try {
            if (isUp(LLM_PORT)) { llmState = "error"; llmError = "Port " + LLM_PORT + " is busy"; return; }
            List<String> cmd = new ArrayList<>(List.of(bin.toString(), "-m", model.toString(),
                    "--host", "127.0.0.1", "--port", String.valueOf(LLM_PORT), "-c", "12288", "--jinja"));
            if (plat.startsWith("macos-arm64")) cmd.addAll(List.of("-ngl", "99"));   // Metal GPU on Apple Silicon
            llm = launch(cmd, bin.getParent(), "ai-engine.log");
            llmState = "loading";
            llmError = "";
            log("AI model loading: " + model.getFileName() + " (" + currentSize + ")");
            Process p = llm;
            new Thread(() -> waitReady(p)).start();
        } catch (Exception e) {
            llmState = "error";
            llmError = e.toString();
        }
    }

    static void waitReady(Process p) {
        for (int i = 0; i < 600 && p.isAlive() && p == llm; i++) {
            try {
                HttpResponse<String> r = http.send(HttpRequest.newBuilder(URI.create("http://127.0.0.1:" + LLM_PORT + "/health"))
                        .timeout(Duration.ofSeconds(2)).build(), HttpResponse.BodyHandlers.ofString());
                if (r.statusCode() == 200) { llmState = "ready"; log("AI model ready"); return; }
            } catch (Exception ignored) { }
            sleep(1000);
        }
        if (p == llm) {
            llmState = "error";
            llmError = "The AI engine stopped - see ai/logs/ai-engine.log";
        }
    }

    static synchronized void stopModel() {
        Process p = llm;
        llm = null;
        if (p != null && p.isAlive()) {
            p.destroy();
            try { if (!p.waitFor(5, java.util.concurrent.TimeUnit.SECONDS)) p.destroyForcibly(); } catch (InterruptedException ignored) { }
            for (int i = 0; i < 20 && isUp(LLM_PORT); i++) sleep(250);
        }
    }

    static void stopAll() {
        stopModel();
        synchronized (children) {
            for (Process p : children) if (p.isAlive()) p.destroy();
            for (Process p : children) {
                try { if (!p.waitFor(5, java.util.concurrent.TimeUnit.SECONDS)) p.destroyForcibly(); } catch (InterruptedException ignored) { }
            }
        }
    }

    // ------------------------------------------------------------------ HTTP
    static void handle(HttpExchange ex) throws IOException {
        try {
            String path = ex.getRequestURI().getRawPath();
            if (path.startsWith("/llm/")) proxy(ex, LLM_PORT, path.substring(4));
            else if (path.startsWith("/kiwix/")) proxy(ex, KIWIX_PORT, path.substring(6));
            else if (path.startsWith("/gh/")) proxy(ex, GH_PORT, path.substring(3));
            else if (path.equals("/api/status")) json(ex, 200, status());
            else if (path.equals("/api/model") && ex.getRequestMethod().equals("POST")) {
                String body = new String(ex.getRequestBody().readAllBytes(), StandardCharsets.UTF_8);
                String size = body.contains("medium") ? "medium" : "small";
                new Thread(() -> startModel(size)).start();
                json(ex, 200, "{\"ok\":true,\"size\":\"" + size + "\"}");
            } else if (path.equals("/data/services.json")) file(ex, root.resolve("maps/services.json"));
            else static_(ex, path);
        } catch (Exception e) {
            try { json(ex, 502, "{\"error\":" + q(e.toString()) + "}"); } catch (Exception ignored) { }
        } finally {
            ex.close();
        }
    }

    static String status() {
        Map<String, Path> m = models();
        StringBuilder sb = new StringBuilder("{");
        sb.append("\"model\":{\"state\":").append(q(llmState)).append(",\"error\":").append(q(llmError))
          .append(",\"current\":").append(q(currentSize)).append(",\"available\":{");
        int i = 0;
        for (var e : m.entrySet()) {
            if (i++ > 0) sb.append(',');
            sb.append(q(e.getKey())).append(":{\"file\":").append(q(e.getValue().getFileName().toString()))
              .append(",\"gb\":").append(String.format(Locale.ROOT, "%.1f", e.getValue().toFile().length() / 1e9)).append('}');
        }
        sb.append("}},\"library\":").append(isUp(KIWIX_PORT)).append(",\"routes\":").append(isUp(GH_PORT))
          .append(",\"data\":").append(Files.exists(root.resolve("maps/services.json")))
          .append(",\"ram_gb\":").append(ramGb()).append(",\"platform\":").append(q(plat)).append('}');
        return sb.toString();
    }

    static final Set<String> HOP = Set.of("connection", "content-length", "host", "transfer-encoding", "upgrade",
            "expect", "keep-alive", "te", "trailer", "proxy-connection", "http2-settings");

    static void proxy(HttpExchange ex, int port, String rest) throws IOException {
        String query = ex.getRequestURI().getRawQuery();
        URI target = URI.create("http://127.0.0.1:" + port + (rest.isEmpty() ? "/" : rest) + (query != null ? "?" + query : ""));
        byte[] body = ex.getRequestBody().readAllBytes();
        HttpRequest.Builder rb = HttpRequest.newBuilder(target).timeout(Duration.ofMinutes(10))
                .method(ex.getRequestMethod(), body.length > 0 ? HttpRequest.BodyPublishers.ofByteArray(body) : HttpRequest.BodyPublishers.noBody());
        ex.getRequestHeaders().forEach((k, vs) -> {
            if (!HOP.contains(k.toLowerCase(Locale.ROOT))) for (String v : vs) try { rb.header(k, v); } catch (IllegalArgumentException ignored) { }
        });
        HttpResponse<InputStream> r;
        try {
            r = http.send(rb.build(), HttpResponse.BodyHandlers.ofInputStream());
        } catch (IOException | InterruptedException e) {
            json(ex, 503, "{\"error\":\"service on port " + port + " is not running yet\"}");
            return;
        }
        r.headers().map().forEach((k, vs) -> {
            if (!HOP.contains(k.toLowerCase(Locale.ROOT)) && !k.startsWith(":")) ex.getResponseHeaders().put(k, vs);
        });
        ex.sendResponseHeaders(r.statusCode(), 0);   // chunked: lets the AI answer stream word by word
        try (InputStream in = r.body(); OutputStream out = ex.getResponseBody()) {
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) > 0) { out.write(buf, 0, n); out.flush(); }
        }
    }

    static void static_(HttpExchange ex, String rawPath) throws IOException {
        String p = URLDecoder.decode(rawPath, StandardCharsets.UTF_8);
        if (p.equals("/")) p = "/index.html";
        Path ui = root.resolve("ai/ui").normalize();
        Path f = ui.resolve(p.substring(1)).normalize();
        if (!f.startsWith(ui) || !Files.isRegularFile(f)) { json(ex, 404, "{\"error\":\"not found\"}"); return; }
        file(ex, f);
    }

    static void file(HttpExchange ex, Path f) throws IOException {
        if (!Files.isRegularFile(f)) { json(ex, 404, "{\"error\":\"not found\"}"); return; }
        String n = f.getFileName().toString();
        String type = n.endsWith(".html") ? "text/html; charset=utf-8" : n.endsWith(".js") ? "text/javascript; charset=utf-8"
                : n.endsWith(".json") ? "application/json; charset=utf-8" : n.endsWith(".css") ? "text/css; charset=utf-8"
                : n.endsWith(".svg") ? "image/svg+xml" : "application/octet-stream";
        ex.getResponseHeaders().set("Content-Type", type);
        ex.getResponseHeaders().set("Cache-Control", "no-cache");
        ex.sendResponseHeaders(200, Files.size(f));
        try (OutputStream out = ex.getResponseBody()) { Files.copy(f, out); }
    }

    static void json(HttpExchange ex, int code, String s) throws IOException {
        byte[] b = s.getBytes(StandardCharsets.UTF_8);
        ex.getResponseHeaders().set("Content-Type", "application/json; charset=utf-8");
        ex.sendResponseHeaders(code, b.length);
        try (OutputStream out = ex.getResponseBody()) { out.write(b); }
    }

    // ------------------------------------------------------------------ helpers
    static List<Path> list(Path dir, String ext) {
        try (var s = Files.list(dir)) {
            return new ArrayList<>(s.filter(p -> p.getFileName().toString().endsWith(ext)).sorted().toList());
        } catch (IOException e) {
            return new ArrayList<>();
        }
    }

    static String q(String s) {
        StringBuilder b = new StringBuilder("\"");
        for (char c : (s == null ? "" : s).toCharArray()) {
            switch (c) {
                case '"' -> b.append("\\\"");
                case '\\' -> b.append("\\\\");
                case '\n' -> b.append("\\n");
                case '\r' -> b.append("\\r");
                case '\t' -> b.append("\\t");
                default -> { if (c < 0x20) b.append(String.format("\\u%04x", (int) c)); else b.append(c); }
            }
        }
        return b.append('"').toString();
    }

    static void sleep(long ms) {
        try { Thread.sleep(ms); } catch (InterruptedException ignored) { }
    }

    static void log(String s) {
        System.out.println(java.time.LocalTime.now().withNano(0) + "  " + s);
    }

    @SuppressWarnings("unused")
    static String join(String... a) { return String.join(" ", Arrays.asList(a)); }
}
