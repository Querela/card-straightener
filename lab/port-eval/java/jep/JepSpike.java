// Plan 13, phase 6: the unchanged Python pipeline inside the JVM via JEP (CPython embedded through JNI).
// Java decodes the image, hands the pixels over as a NumPy array without a file, and gets JSON back.
// Build and run: lab/port-eval/java/jep/run.sh (needs the venv of that script).
import java.awt.image.BufferedImage;
import java.io.File;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import javax.imageio.ImageIO;
import jep.JepConfig;
import jep.NDArray;
import jep.SharedInterpreter;

public class JepSpike {
    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]);
        int repeat = Integer.parseInt(args[1]);
        long t0 = System.nanoTime();
        SharedInterpreter.setConfig(new JepConfig().addIncludePaths(
                root.resolve("lab/port-eval/py").toString(), root.resolve("src").toString())); // .pth files of the editable install are not read via PYTHONPATH
        try (SharedInterpreter py = new SharedInterpreter()) {
            py.exec("import json, time, portlab");
            double initS = (System.nanoTime() - t0) / 1e9;
            System.out.printf("init (JVM->CPython, imports) %.2f s%n", initS);
            Path out = root.resolve("out/port-eval/java-jep");
            Path results = root.resolve("out/port-eval/results/java-jep.jsonl");
            Files.createDirectories(results.getParent());
            List<String> rows = new ArrayList<>();
            for (int a = 2; a < args.length; a++) {
                String stem = args[a];
                BufferedImage img = ImageIO.read(root.resolve("out/port-eval/python/" + stem + "/source.png").toFile());
                int w = img.getWidth(), h = img.getHeight();
                int[] argb = img.getRGB(0, 0, w, h, null, 0, w);
                byte[] rgb = new byte[w * h * 3];
                for (int i = 0; i < w * h; i++) {
                    rgb[3 * i] = (byte) (argb[i] >> 16); rgb[3 * i + 1] = (byte) (argb[i] >> 8); rgb[3 * i + 2] = (byte) argb[i];
                }
                double[] walls = new double[repeat];
                String json = null;
                for (int r = 0; r < repeat; r++) {
                    long t = System.nanoTime();
                    py.set("rgb", new NDArray<>(rgb, true, h, w, 3)); // unsigned -> numpy uint8, shape (h, w, 3)
                    py.exec("res = portlab.run_full(rgb, '" + stem + "'); res.pop('timings', None); out_json = json.dumps(res)");
                    json = (String) py.getValue("out_json");
                    walls[r] = (System.nanoTime() - t) / 1e9;
                }
                java.util.Arrays.sort(walls);
                Files.createDirectories(out.resolve(stem));
                Files.writeString(out.resolve(stem).resolve("full.json"), json + "\n");
                String row = String.format(java.util.Locale.ROOT, "{\"variant\": \"java-jep\", \"runtime\": \"JDK %s + JEP\", \"image\": \"%s\", \"full_s\": %.3f%s}",
                        System.getProperty("java.version"), stem, walls[repeat / 2], rows.isEmpty() ? String.format(java.util.Locale.ROOT, ", \"init_s\": %.3f", initS) : "");
                rows.add(row);
                System.out.printf("%-9s full %.2f s%n", stem, walls[repeat / 2]);
            }
            Files.write(results, rows);
        }
    }
}
