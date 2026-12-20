# Printing to a Brother Laser From the command line on Linux

This will work from WSL and the only assumption it makes is your printer is connected on 192.168.1.5.

```sh
sudo apt-get update
sudo apt-get install cups-client cups-pdf printer-driver-brlaser
sudo lpadmin -p "MFC-L2740DW" -E -v ipp://192.168.1.5/ipp/print -m everywhere
lpoptions -p MFC-L2740DW -o print-quality=5
cd /mnt/c/Users/JustinDearing/source/repos/christmas-cards/
lp -d MFC-L2740DW avery_5160_labels.pdf
```

Or skip the file and pipe the PDF straight to the printer. `-o print-scaling=none` keeps the
printer from scaling the page to fit, which would misalign the labels:

```sh
xmascards labels print labels.csv - | lp -d MFC-L2740DW -o print-scaling=none
```

Or let xmascards run `lp` with the right options (actual size, 600 dpi):

```sh
xmascards labels print --printer MFC-L2740DW
```

## Print at 600 dpi

With the IPP Everywhere driver, CUPS sends "Normal" quality pages to the MFC-L2740DW as a
200 dpi raster. The printer prints those about 2.5% small, shrinking toward the top-left
corner, so the right-hand column of labels lands about 5 mm left and its text runs off the
labels. At "High" quality (`print-quality=5`) CUPS sends 600 dpi and the page prints at
full size.

The `lpoptions` line above makes High quality your default for this printer. To set it
for one job only, add `-o print-quality=5` to `lp`.

## When the labels don't line up

1. Print the label outlines on plain paper, or your real labels with the outlines drawn
   over them:

   ```sh
   xmascards labels template - | lp -o print-scaling=none
   xmascards labels print labels.csv - --borders | lp -P 1 -o print-scaling=none
   ```

2. Measure from the left line of the first column to the right line of the third. It
   should be 20.64 cm (8⅛″). Measure from the top line of the first row to the bottom line
   of the tenth. It should be 25.4 cm (10″). If both are short, the page is printing small:
   check that it is printing at 600 dpi (above).

3. If the sizes are right but the outlines don't match a label sheet held against them up
   to the light, check how the sheet sits in the tray, or try the manual feed slot
   (`-o media-source=manual -o media-type=labels`).
