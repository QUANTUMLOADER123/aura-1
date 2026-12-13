# SecLists

Источник: https://github.com/danielmiessler/SecLists (официальный README проекта)

### About SecLists

SecLists is the security tester's companion. It's a collection of multiple types of lists used during security assessments, collected in one place. List types include usernames, passwords, URLs, sensitive data patterns, fuzzing payloads, web shells, and many more. The goal is to enable a security tester to pull this repository onto a new testing box and have access to every type of list that may be needed.

This project is maintained by Daniel Miessler, Jason Haddix, Ignacio Portal and g0tmi1k.

- - -

### Repository details

<!-- This badge is automatically updated by a GitHub Action. Do not edit manually. -->

- - -

### Install

**Zip**

```
wget -c https://github.com/danielmiessler/SecLists/archive/master.zip -O SecList.zip && unzip SecList.zip && rm -f SecList.zip
```

**Git: No commit history (faster)**

```
git clone --depth 1 https://github.com/danielmiessler/SecLists.git
```

**Git: Complete**

```
git clone https://github.com/danielmiessler/SecLists.git
```

**Kali Linux** (Tool Page)

```
apt -y install seclists
```

**BlackArch** (Tool Page)

```
sudo pacman -S seclists
```

- - -

### Attribution

See [CONTRIBUTORS.md](CONTRIBUTORS.md)

- - -

### Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md)

- - -

### Similar Projects

- Assetnote Wordlists: High quality wordlists for content and subdomain discovery which are automatically updated every month.
- fuzz.txt: Wordlists of "potentially dangerous" files.
- FuzzDB: Dictionary of attack patterns and primitives for black-box application fault injection and resource discovery. 
- PayloadsAllTheThings: A list of useful payloads and bypass for Web Application Security and Pentest/CTF 
- BiblePass: Wordlists compiled from Bible verses
- SamLists: Data-driven wordlists containing HTTP parameter names, directory names and filenames.

### Wordlist Tools

- Cook: A wordlist framework. An overpowered wordlist generator, splitter, merger, finder and saver. Cook facilitates the creation of permutations and combinations with a variety of encodings and many more features.
- Wl: CLI utility for converting strings to a given casing style.
- CeWL: Custom Word List generator.
- Genoveva: From a word list, it generates up to 17,335,754 combinations per word, mixing lowercase, capitalized, uppercase, full and partial L33T (for each vowel and "s"), reverse, numbers from 1 to 4 digits, dates in mmddyyyy format from 1950 to 2030, date format mmddyy, symbols at the end, symbols between name and date...

Also checkout the `.bin` directory in this repository. We have a number of wordlist generators and mutators there.

- - -

### 💜 Support This Project

<a href="https://github.com/sponsors/danielmiessler"></a>
<a href="https://github.com/sponsors/ItsIgnacioPortal"></a>

**We spend hundreds of hours a year on open source. If you'd like to help support this project, you can sponsor us here:**  
**danielmiessler** (founder)
**ItsIgnacioPortal** (current maintainer since 2021)

- - -

### Licensing

This project is licensed under the [MIT license](LICENSE).

<sup>NOTE: Downloading this repository is likely to cause a false-positive alarm by your anti-virus or anti-malware software, the filepath should be whitelisted. There is nothing in SecLists that can harm your computer as-is, however it's not recommended to store these files on a server or other important system due to the risk of local file include attacks.</sup>