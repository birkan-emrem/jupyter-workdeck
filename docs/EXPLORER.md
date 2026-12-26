# Explore files in Workdeck

Double-click a file in **Files**. Use **View** to switch between the representations available for that file. If an editable file opens directly in the editor, choose **Tools → Inspect** after saving your changes. You can also select one file and choose **Inspect file** from the file-list menu.

## Try a project

Open `examples/workdeck_demo.ipynb` in the extracted source tree. Run the workspace cell. The example folder contains two fictional datasets and a crystal structure.

1. Open `survey.csv`. Sort by year, filter for `North` and switch to **Plot**. Select `year` on X and `satisfaction` on Y. Compare with `South`. Use **Missing** to find the unreported value.
2. Open `places.geojson` and select a feature. Check its attributes, switch to **Table** and compare visits. The **Map** view draws local geometry in longitude and latitude. It does not need a tile server.
3. Open `MoS2/layer.xyz`. Rotate the structure and inspect the source using **Raw**. Return to Files without losing your survey tab.

To start your own project, run `workspace("My Project", ".", actions=True, editor=True)`. Open **Templates** and choose **Data analysis**, **Assignment** or **Report**. Enter a new folder name. If creation stops midway, inspect the folder before trying again. Workdeck creates starter files without running them.

## Tables and plots

| Input | Available views |
| --- | --- |
| CSV, TSV, TAB | Column sorting, filtering, missing values, statistics and plotting |
| JSON record arrays, JSONL, NDJSON | Record columns and basic summaries |
| DAT, DATA, numeric text, XVG, ENER | Numeric columns with recognized labels or generated column names |
| XLSX, XLSM, XLS, ODS | Worksheet selector and the same table tools with `office` |
| Parquet | First batch with `data` |
| NPY, HDF5, NetCDF | Numeric array or dataset samples with `data` or `science` |

**Export CSV** saves the filtered sample. It cannot replace the original workbook or preserve cell formatting. Spreadsheet previews use the first row as headings, cached cell values and no macro execution. They do not recalculate formulas. The ODS view reads stored rows without expanding repeated rows. For ordinary delimited files, a first row without numeric values is treated as headings. Check Raw if your file has no header, quoted multiline records or a nonstandard delimiter.

Select a column heading to sort, then choose **Statistics**. Counts, mean, median, extremes and sample standard deviation apply to the filtered sample. Empty cells, NA, N/A, NaN, null, none and a lone dash count as missing. Numeric statistics ignore other nonnumeric cells. Distinct counts use nonmissing text values.

**Plot** supports lines, scatter, bars, histograms and a numeric heatmap. A second series can share the vertical scale for lines and scatter. Missing numeric pairs are omitted. Lines connect retained points in row order, including across gaps. Sort or filter first. ISO date strings on X use a UTC time axis. Categories use row order with labels on hover. Use **PNG** on an axis chart to save a snapshot.

The table contains at most 2,000 rows, 64 columns and 48,000 cells. A character budget can stop the sample earlier. Individual cells can be shortened to 512 characters. Table pages contain 100 rows. Delimited text uses a 2 MB input window. Live CSV and TSV use recent rows. Quoted records crossing a window boundary can be incomplete. Workbooks have a 32 MiB file limit, plus limits on compressed document parts. Parquet uses the first batch. For higher-dimensional numeric datasets, the leading indices are zero and the last two dimensions form the table. Use your analysis library for full-data statistics.

## Documents, trees and media

- Markdown supports rendered and source views. PDF and images retain the browser viewer. Text extraction covers DOCX, PPTX, ODT and ODP with `office`. Layout, embedded objects, comments and charts may be absent.
- JSON, GeoJSON and notebook files have an expandable tree. YAML and XML use `structured`. Tree previews are bounded to 1.5 MB of input, 12,000 nodes and 40 levels. Notebook code is displayed as data. XML declarations with document types are rejected.
- The offline map supports points, lines, polygons, multiparts and collections in geographic coordinates. Pan and zoom, then click to inspect the nearest geometry. There is no reprojection or antimeridian correction.
- Small MP3, WAV, FLAC, M4A, Ogg, MP4 and WebM files use browser controls. Playback depends on browser codecs. The inline limit is 12 MiB.

## Large files and live updates

**Smart** chooses a view for each file. **Raw first** selects the text or hex view. **Remember** stores a choice per extension in this browser. These preferences control display. Readers still inspect the file to discover available views.

**Raw** shows UTF-8 text with replacement characters for invalid bytes. **Hex** shows byte offsets, hexadecimal bytes and printable characters. Possible secrets can be masked or withheld. Use **Download** for the original file within the transfer limits. Do not rely on pattern matching to protect confidential data.

- Move by **Head**, **Tail**, previous page or next page. Text pages are around 48 KiB. Hex pages are 2 KiB. Line numbers beyond the initial 4 MiB can be page-relative, marked with a plus sign. **Go** locates a one-based line by scanning in 4 MiB steps, or a zero-based byte in Hex.
- **Find on page** highlights up to 1,000 matches. Select `.*` for a regular expression. **Scan next** checks subsequent pages until a match or end of file. Stop a scan with the same button. A match split between pages can be missed. Regex searches run in a time-limited browser worker. Very dense pages fall back to plain text.
- **Wrap**, **Syntax** and **Copy page** affect the current text page. Highlighting is approximate. Clipboard access depends on browser permission.
- Choose **Live** to follow a changing file while it is active and visible. With `watch=False` use **Refresh**. The default polling interval is five seconds. Network filesystem caches may delay updates. Only recognized records and complete frames can be shown reliably. Pausing Live leaves the current view on screen.

## Code, comparisons and Git

**Tools** in the editor provides a local symbol outline, line jump and word completion from the open buffer. Type a prefix, choose **Complete**, then select a matching identifier. Outline detection recognizes common declarations and headings, including Python, JavaScript, R and Markdown. It does not resolve imports or run project code. Use **Find** for text navigation and **Review changes** before saving.

Select two files with Ctrl/Cmd-click, then choose **Compare selection** in the file-list menu. A side-by-side diff compares up to 128 KiB and 1,500 lines of each file, clipping lines at 1,000 characters. For two to six compatible tables use **Overlay plots** and select common column names. Check units, sample ranges and time alignment. The text diff always uses the first two selected entries.

Select two folders the same way. Workdeck compares visible names and types at the current level. It examines up to 1,000 entries per directory, skipping symbolic links and restricted names. For same-size files up to 1 MiB it compares bytes within an 8 MiB comparison budget. The table distinguishes unchecked pairs. Subfolders are listed without recursion.

With the `git` extra, choose **Git overview** in a project folder. Workdeck shows local branches, the last 12 first-parent commit subjects and a sample of tracked changes from the first 300 index entries. **Tools → Git** shows file status and a small HEAD-to-disk diff for tracked files. Save the editor first to include current changes. The folder view omits untracked files and staged deletions absent from the index. It does not modify the index, run Git commands or contact remotes. Use an ordinary trusted checkout under the workspace root. Linked worktrees and alternate object stores are unsupported.

## Calculations and trajectories

| File or recognized content | Interpretation |
| --- | --- |
| VASP OUTCAR, OSZICAR, renamed text outputs | Ionic and electronic energy records, force-block positions when available |
| vasprun.xml, DOSCAR, EIGENVAL | Completed ionic energy blocks, total density of states or tabulated eigenvalues |
| QE output | Recognized total energy, accuracy and force records. ATOMIC_POSITIONS blocks need a known atom count and supported units |
| CP2K, ORCA, Gaussian | Selected printed energy records. CP2K ENER uses standard seven-column output |
| GROMACS | GRO coordinates, XVG numeric curves, selected fixed-width log energies, temperature and pressure |
| LAMMPS | Step-based thermodynamic tables and orthogonal dump coordinates in supported column layouts |
| Training and solver logs | Labelled loss, validation loss, accuracy and residual values |
| XTC, TRR, DCD | Recent coordinate frames using `trajectories`. Choose **Topology** to attach a matching GRO or PDB |
| CHGCAR, CHG, PARCHG, AECCAR, LOCPOT, ELFCAR, Cube and XSF | Section planes and a rotatable surface using `volumes` |

Output detection uses a tail window of up to 2 MB and retains at most 2,000 samples per trace. The occurrence number is relative to each trace. It may differ from the physical time, iteration number or a different trace’s occurrence. Use **Atoms** to switch from a recognized energy chart to a position sequence when both are available. The file must contain coordinates. Live mode cannot reconstruct motion from energies alone.

Text trajectories use a recent 12 MiB window. Frames are capped at 100,000 atoms each, 60 frames and 240,000 positions total. Truncated or incomplete frames can delay updates. For long fixed-cell direct XDATCAR files the viewer can follow recent configurations. Repeated headers and unsupported coordinate modes can limit playback to the initial sample. Binary readers may scan a trajectory to index it. For large runs prefer a smaller periodic export. XTC, TRR and GRO coordinates are converted from nanometres to ångströms. DCD and LAMMPS dump inputs assume ångströms. Topology labels require the same atom count and order. The order cannot be verified automatically. GRO labels are inferred. Missing labels appear as X.

**Volume** previews the first scalar field. Choose a grid axis and plane, or enter an interior level and choose **Isosurface**. Drag to rotate the surface, Shift-drag to pan and scroll to zoom. The source must have at most 32 million grid points and be at most 768 MiB. Sections show grid indices with up to 48 samples per axis. The mesh uses sampled values and cell vectors and may be further coarsened. Atom markers are capped at 1,000. VASP charge values are divided by cell volume for an electron density display. LOCPOT uses eV and ELFCAR is dimensionless. Cube and XSF retain scalar file units. Additional spin fields, augmentation data and multi-orbital cubes are outside this preview. Verify quantitative results with specialist software.

See [workspace controls](WORKSPACE.md) for molecular measurements, filters and display limits. See [installation](INSTALLATION.md) for optional packages.
