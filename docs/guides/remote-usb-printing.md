---
title: Remote USB Printing
parent: User Guides
nav_order: 6
---

# Remote USB Printing

Set up a computer to print Bullwheel labels on a Zebra printer plugged into it by USB.

Bullwheel can't reach printers outside the store's network. Use this guide to print anywhere else, for
example at a ski swap.

**Time:** about 15 to 30 minutes, once per computer. After that, printing works as usual.

**You need:**

- a computer with Windows 10 or 11, with permission to install programs
- a Zebra label printer with labels loaded, and its power cable
- a USB-A to USB-B cable (the square-ended kind printers use)
- internet access and your Bullwheel login

## Step 1: Install the printer driver

**Check first.** Plug the printer in and turn it on. In Windows, open **Settings ▸ Bluetooth & devices ▸ Printers
& scanners**. If your Zebra printer is listed and doesn't say *Offline*, go to
[Step 2](#step-2-install-the-print-service). This is often the case on the warehouse laptops.

1. Find your printer's model on its label, for example **ZD410**.
2. Search the web for `<printer model> Zebra printer driver`. **Only download from zebra.com.**
3. On the printer's page, download the latest **Windows Printer Driver v10** and accept the licence.
4. In your **Downloads** folder, right-click the ZIP file (its name starts with `zddriver`) and choose
   **Extract All**.
5. Open the extracted folder and double-click the program whose name starts with
   **zd**. Choose **Yes** if Windows asks for
   permission.
6. Keep the suggested folder and continue to the end. Leave **Run the printer installation wizard** ticked
   and press **Finish**.
7. In the wizard, choose **Install Printer Driver** and accept the licence.
8. When asked for the port, choose **USB Port**. Then plug in the printer, or unplug it and plug it back in.
9. Select your printer and press **Finish**. You can give it a name if you like.

Your printer should now be listed in **Printers & scanners**.

## Step 2: Install the print service

The **Bullwheel USB Print Service** is a small program that passes labels from Bullwheel to your printer.

### Install it

1. Open the
   [print service's latest release](https://github.com/Barries-Development-Team/Bullwheel-USB-Print-Service/releases/latest).
2. Under **Assets**, click **BullwheelUSBPrintService.exe** to download it.
3. Move the file out of **Downloads** to a folder where it can stay, such as a new **Bullwheel** folder in
   **Documents**.
4. Double-click it.

**Did Windows or your antivirus show a warning?** Check that you downloaded the file from the link above. If you
did, you can allow it. On the blue *Windows protected your PC* screen, choose **More info ▸ Run anyway**. If
you got the file anywhere else, delete it.

No window opens. Instead, a **ski lift chair** icon appears near the clock. If you don't see it, click the
**^** arrow.

### Set it up

**Right-click** the ski lift chair icon for each of these:

1. **Target Printer**: choose your Zebra printer.
2. **Allowed Origins ▸ Add Origin…**: enter Bullwheel's web address. To get it, open Bullwheel in your
   browser, click the address bar, and copy the address. It starts with `https://`.
3. **Start with Windows**: make sure it's ticked, so the service starts whenever you sign in.

If you move the program later, untick **Start with Windows** and tick it again.

## Step 3: Choose a printer in Bullwheel

Bullwheel needs a **Label Printer** record for your printer's **model**. Everyone with the same model shares
one record, so it probably exists already.

1. In Bullwheel, open **Label Printing ▸ Label Printers**.
2. Look for your model with "Browser" in the name, for example **ZD410-203dpi Browser Printer**.

Found it? Go to [Step 4](#step-4-print-a-test-label).

### If there isn't one

**Only managers can add a printer.** Send your manager the printer's model, and ask them to do this:

1. On the Label Printers list, add a new Label Printer.
2. Fill it in:

| Field | Enter |
|---|---|
| **Printer Name** | The model, its DPI and "Browser Printer", such as `ZD410-203dpi Browser Printer` |
| **Location** | Leave it empty |
| **Media Type** | **Direct Thermal** if the printer uses no ribbon, like the ZD410. **Thermal Transfer** if it uses an ink ribbon, like the ZD420 |
| **DPI** | The printer's DPI. It must match, or labels print at the wrong size |
| **Connection Method** | **Browser** |

3. Press **Save**.

## Step 4: Print a test label

1. In Bullwheel, open any product and choose **Print Labels**, then a tag that suits your printer.
2. Choose the Browser printer from Step 3 and press **Print**.
3. The first time, your browser may ask to let Bullwheel **connect to devices on your local network** or
   **this device**. Choose **Allow**. Printing won't work without it.

If a label comes out, you're done.

## Troubleshooting

| Problem | Try this |
|---|---|
| **Bullwheel Print Service Unavailable** | Look for the ski lift chair icon near the clock. If it isn't there, start the program again. If it is, see the next two rows. |
| The message says **This origin is not allowed to print** or **could not be reached** | Right-click the icon and open **Allowed Origins**. Bullwheel's address must be there exactly, starting with `https://`. |
| You chose **Block** when the browser asked for permission | Click the icon to the left of the web address, open the site's settings, allow local network access, and reload the page. |
| The message says the printer **is offline** | Check the printer's power and USB cable, then check **Target Printer**. |
| Bullwheel says **sent**, but nothing prints | Right-click the icon and check **Target Printer**. Then look for a stuck job in **Printers & scanners**. |
| My printer isn't in Bullwheel's print window | The printer's **Media Type** may not suit that tag. Try another tag, or ask a manager. |
| **Bullwheel USB Print Service is already running** | That's fine. It only needs to run once. If you see it every time you sign in, the program is starting twice: press **Windows + R**, enter `shell:startup`, and delete its file there. **Start with Windows** will still start it. |

**Still stuck?** Right-click the icon, choose **Open Log File**, and send the file to your manager along with a
photo of the message.
