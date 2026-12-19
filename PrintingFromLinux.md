# Printing to a Brother Laser From the command line on Linux

This will work from WSL and the only assumption it makes is your printer is connected on 192.168.1.5.

```sh
sudo apt-get update
sudo apt-get install cups-client cups-pdf printer-driver-brlaser
sudo lpadmin -p "MFC-L2740DW" -E -v ipp://192.168.1.5/ipp/print -m everywhere
cd /mnt/c/Users/JustinDearing/source/repos/christmas-cards/
lp -d MFC-L2740DW avery_5160_labels.pdf
```

Or skip the file and pipe the PDF straight to the printer. `-o print-scaling=none` keeps the
printer from scaling the page to fit, which would misalign the labels:

```sh
xmascards labels print labels.csv - | lp -d MFC-L2740DW -o print-scaling=none
```

## When the labels don't line up

1. Print the label outlines on plain paper:

   ```sh
   xmascards labels template - | lp -o print-scaling=none
   ```

   Or print your real labels with the outlines drawn over them:

   ```sh
   xmascards labels print labels.csv - --borders | lp -P 1 -o print-scaling=none
   ```

2. Measure from the left line of the first column to the right line of the third. It
   should be 20.64 cm (8⅛″). Measure from the top line of the first row to the bottom line
   of the tenth. It should be 25.4 cm (10″).

3. If they come out short, the printer is shrinking the page. (CUPS sends this printer's
   raster at exactly the right size.) Divide the expected distance by the measured one, and
   pass the results as `--scale-x` and `--scale-y` to `labels print`, `labels template` or
   `labels return-address`. Once a test print measures correctly, set `label_scale_x` and
   `label_scale_y` in `settings.toml` so every PDF gets them. The page is stretched from
   its top-left corner, which is where this printer's shrink starts from.
