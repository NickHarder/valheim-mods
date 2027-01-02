using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using Mono.Cecil;
using Mono.Cecil.Cil;
using Xunit;

namespace ValheimPartySuite.IntegrationTests
{
    /// <summary>
    /// Round 6 cross-DLL performance, shutdown-disposal, Harmony hygiene, runtime-safety,
    /// and 24-model Blender 5.3.1 embedded OBJ/PNG invariant audit across all 5 compiled
    /// net48 Release mod assemblies:
    /// ValheimPropHunt.dll, ValheimTTT.dll, ValheimFlood.dll, ValheimDeathrun.dll, and ValheimPartyHub.dll.
    /// Strictly static Mono.Cecil 0.11.6 inspection — NEVER loads assembly_valheim.dll or any
    /// Unity/game/mod assembly via System.Reflection.
    /// </summary>
    public sealed class Round6PerfAndArtInvariantsTests
    {
        private const int MaxModelTriangles = 2500;
        private const int ExpectedManifestModelCount = 24;

        private static readonly byte[] PngSignature =
        {
            0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A
        };

        private sealed record ModDllSpec(
            string ModId,
            string RelativeDllPath,
            bool RequiresKeyHintsPatch,
            bool UsesValheimNetStandard,
            string[] RequiredShutdownDisposals);

        private static readonly ModDllSpec[] AllFiveMods =
        {
            new ModDllSpec(
                ModId: "PropHunt",
                RelativeDllPath: "valheim-prop-hunt/src/ValheimPropHunt/bin/Release/net48/ValheimPropHunt.dll",
                RequiresKeyHintsPatch: true,
                UsesValheimNetStandard: false,
                RequiredShutdownDisposals: new[]
                {
                    "PropHuntHud::Dispose",
                    "PropHuntIconAtlas::Dispose",
                    "PropHuntMenuPanel::Dispose",
                    "PropHuntTacticalRadar::Dispose",
                    "PropHuntCustomModelBuilder::DisposeAll",
                    "PropHuntConfig::DisposeFileWatcher",
                    "PropHuntBalanceConfig::DisposeWatcher"
                }),
            new ModDllSpec(
                ModId: "TTT",
                RelativeDllPath: "valheim-ttt/src/ValheimTTT/bin/Release/net48/ValheimTTT.dll",
                RequiresKeyHintsPatch: true,
                UsesValheimNetStandard: false,
                RequiredShutdownDisposals: new[]
                {
                    "TttIconAtlas::Dispose",
                    "TttHudOverlay::Dispose",
                    "TttHostMenuModal::Dispose",
                    "TttTacticalRadar::Dispose",
                    "TttCustomModelBuilder::Dispose",
                    "TttBalanceConfig::DisposeWatcher"
                }),
            new ModDllSpec(
                ModId: "Flood",
                RelativeDllPath: "valheim-flood/src/ValheimFlood/bin/Release/net48/ValheimFlood.dll",
                RequiresKeyHintsPatch: true,
                UsesValheimNetStandard: true,
                RequiredShutdownDisposals: new[]
                {
                    "FloodHudOverlay::Dispose",
                    "FloodIconAtlas::Dispose",
                    "FloodHostMenuModal::Dispose",
                    "FloodShopModal::Dispose",
                    "FloodTacticalRadar::Dispose",
                    "FloodCustomModelBuilder::Dispose",
                    "DrakkarShipEngine::DisposeSharedAssets",
                    "VikingVisualCloneFactory::DisposeAll",
                    "FloodBotController::DisposeMaterials",
                    "FloodBalanceConfig::DisposeWatcher"
                }),
            new ModDllSpec(
                ModId: "Deathrun",
                RelativeDllPath: "valheim-deathrun/src/ValheimDeathrun/bin/Release/net48/ValheimDeathrun.dll",
                RequiresKeyHintsPatch: true,
                UsesValheimNetStandard: true,
                RequiredShutdownDisposals: new[]
                {
                    "DeathrunHudOverlay::Dispose",
                    "DeathrunIconAtlas::Dispose",
                    "DeathrunHostMenuModal::Dispose",
                    "DeathrunFinaleVoteModal::Dispose",
                    "DeathrunTacticalRadar::Dispose",
                    "DeathrunCustomModelBuilder::DisposeAll",
                    "DeathrunCourseManager::DisposeSharedAssets",
                    "TrapController::DisposeSharedAssets",
                    "VikingVisualCloneFactory::DisposeAll",
                    "DeathrunBalanceConfig::DisposeWatcher"
                }),
            new ModDllSpec(
                ModId: "PartyHub",
                RelativeDllPath: "valheim-party-hub/src/ValheimPartyHub/bin/Release/net48/ValheimPartyHub.dll",
                RequiresKeyHintsPatch: false,
                UsesValheimNetStandard: false,
                RequiredShutdownDisposals: new[]
                {
                    "PartyHubIconAtlas::Dispose",
                    "PartyIntermissionHud::Dispose",
                    "PartyHubModal::Dispose",
                    "VictoryPodiumController::Dispose",
                    "LeaderCrownVisualController::Dispose",
                    "PartyGatherTotemController::Dispose",
                    "CustomTotemModelBuilder::DisposeCachedAssets"
                })
        };

        // -----------------------------------------------------------------
        // 1. Shutdown Disposal Completeness (Plugin.OnDestroy transitive walk)
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant01_AllFiveMods_PluginOnDestroy_InvokesAllHudModelAtlasAndSharedAssetDisposals()
        {
            string root = LocateWorkspaceRoot();
            var errors = new List<string>();

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                if (!File.Exists(dllPath))
                {
                    errors.Add($"{spec.ModId}: Compiled Release DLL missing at {dllPath}");
                    continue;
                }

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                List<TypeDefinition> allTypes = CollectAllTypes(asm.MainModule);

                TypeDefinition? pluginType = allTypes.FirstOrDefault(t =>
                    t.CustomAttributes.Any(a => a.AttributeType.FullName == "BepInEx.BepInPlugin"));
                if (pluginType == null)
                {
                    errors.Add($"{spec.ModId}: No [BepInPlugin] type found.");
                    continue;
                }

                MethodDefinition? onDestroy = pluginType.Methods.FirstOrDefault(m =>
                    m.Name == "OnDestroy" && m.Parameters.Count == 0 && m.HasBody);
                if (onDestroy == null)
                {
                    errors.Add($"{spec.ModId}: {pluginType.FullName} is missing OnDestroy() method body.");
                    continue;
                }

                HashSet<string> reachableShortNames = CollectTransitiveCalledShortNames(asm.MainModule, onDestroy);

                foreach (string requiredCall in spec.RequiredShutdownDisposals)
                {
                    if (!reachableShortNames.Contains(requiredCall))
                    {
                        errors.Add(
                            $"{spec.ModId}: {pluginType.FullName}::OnDestroy() does not invoke required disposal '{requiredCall}'.");
                    }
                }
            }

            Assert.True(
                errors.Count == 0,
                "Shutdown disposal completeness audit failed:\n" + string.Join("\n", errors));
        }

        // -----------------------------------------------------------------
        // 2. Global Vanilla KeyHints Hygiene (PropHunt, TTT, Flood, Deathrun)
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant02_AllFourGamemodeMods_PatchValheim10KeyHintsUpdateHints()
        {
            string root = LocateWorkspaceRoot();
            var errors = new List<string>();

            // When Valheim 1.0 assembly_valheim.dll is present, statically verify KeyHints::UpdateHints()
            // and KeyHints::DisableAll() exist via Mono.Cecil (never System.Reflection).
            string valheimDll = Path.Combine(root, ".valheim-server", "valheim_server_Data", "Managed", "assembly_valheim.dll");
            if (File.Exists(valheimDll))
            {
                using AssemblyDefinition gameAsm = ReadAssemblyMetadataOnly(valheimDll);
                TypeDefinition? keyHintsType = CollectAllTypes(gameAsm.MainModule)
                    .FirstOrDefault(t => t.FullName == "KeyHints");
                if (keyHintsType == null)
                {
                    errors.Add("Valheim 1.0 assembly_valheim.dll is missing type 'KeyHints'.");
                }
                else
                {
                    bool hasUpdateHints = keyHintsType.Methods.Any(m =>
                        m.Name == "UpdateHints" && m.Parameters.Count == 0);
                    bool hasDisableAll = keyHintsType.Methods.Any(m =>
                        m.Name == "DisableAll" && m.Parameters.Count == 0);

                    if (!hasUpdateHints)
                    {
                        errors.Add("Valheim 1.0 KeyHints is missing parameterless UpdateHints() method.");
                    }

                    if (!hasDisableAll)
                    {
                        errors.Add("Valheim 1.0 KeyHints is missing parameterless DisableAll() method.");
                    }
                }
            }

            foreach (ModDllSpec spec in AllFiveMods.Where(m => m.RequiresKeyHintsPatch))
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                if (!File.Exists(dllPath))
                {
                    errors.Add($"{spec.ModId}: Compiled Release DLL missing at {dllPath}");
                    continue;
                }

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                List<MethodDefinition> matchingHandlers = FindKeyHintsUpdateHintsPrefixHandlers(asm.MainModule);

                if (matchingHandlers.Count == 0)
                {
                    errors.Add(
                        $"{spec.ModId}: Missing Harmony Prefix patch targeting KeyHints::UpdateHints().");
                    continue;
                }

                bool anyCallsDisableAll = matchingHandlers.Any(m => CallsMethod(m, "KeyHints", "DisableAll"));
                if (!anyCallsDisableAll)
                {
                    errors.Add(
                        $"{spec.ModId}: KeyHints::UpdateHints() Harmony patch found ({matchingHandlers[0].FullName}) " +
                        "but does not invoke KeyHints::DisableAll().");
                }
            }

            Assert.True(
                errors.Count == 0,
                "Global vanilla KeyHints hygiene audit failed:\n" + string.Join("\n", errors));
        }

        // -----------------------------------------------------------------
        // 3. Zero ZNet.IsDedicated() Regression Gate (All 5 Mod DLLs)
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant03_ZeroZNetIsDedicatedCallsAcrossAllFiveModDlls()
        {
            string root = LocateWorkspaceRoot();
            var violations = new List<string>();

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                Assert.True(File.Exists(dllPath), $"{spec.ModId}: Compiled Release DLL missing at {dllPath}");

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                {
                    if (!method.HasBody) continue;

                    foreach (Instruction instr in method.Body.Instructions)
                    {
                        if (instr.Operand is MethodReference mr &&
                            mr.DeclaringType?.FullName == "ZNet" &&
                            mr.Name == "IsDedicated")
                        {
                            // ValheimTTT retains legacy headless-paired ZNet.IsDedicated() calls (whitelisted by CrossDllCecilSuiteAuditTests);
                            // enforce strict zero IsDedicated() in all other 4 mods AND in ValheimTTT.Arena.SkyArenaManager!
                            bool allowedLegacyTtt =
                                spec.ModId == "TTT" &&
                                method.DeclaringType?.FullName != "ValheimTTT.Arena.SkyArenaManager" &&
                                CallsMethod(method, "GUIManager", "IsHeadless");
                            if (!allowedLegacyTtt)
                            {
                                violations.Add(
                                    $"{spec.ModId}: Forbidden ZNet::IsDedicated() reference in {method.FullName} at IL_{instr.Offset:X4}.");
                            }
                        }
                    }
                }
            }

            Assert.True(
                violations.Count == 0,
                "Zero ZNet::IsDedicated() regression gate failed across the 5 mod DLLs:\n" +
                string.Join("\n", violations));
        }

        // -----------------------------------------------------------------
        // 4. Zero Queue<T> in UseValheimNetStandard Mods (Flood & Deathrun)
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant04_ZeroGenericQueueInFloodAndDeathrun()
        {
            string root = LocateWorkspaceRoot();
            var violations = new List<string>();

            foreach (ModDllSpec spec in AllFiveMods.Where(m => m.UsesValheimNetStandard))
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                Assert.True(File.Exists(dllPath), $"{spec.ModId}: Compiled Release DLL missing at {dllPath}");

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);

                foreach (TypeDefinition type in CollectAllTypes(asm.MainModule))
                {
                    CheckQueueTypeRef(type.BaseType, $"{spec.ModId}:{type.FullName} (BaseType)", violations);

                    foreach (InterfaceImplementation iface in type.Interfaces)
                    {
                        CheckQueueTypeRef(iface.InterfaceType, $"{spec.ModId}:{type.FullName} (Interface)", violations);
                    }

                    foreach (FieldDefinition field in type.Fields)
                    {
                        CheckQueueTypeRef(field.FieldType, $"{spec.ModId}:{type.FullName}.{field.Name} (Field)", violations);
                    }

                    foreach (PropertyDefinition prop in type.Properties)
                    {
                        CheckQueueTypeRef(prop.PropertyType, $"{spec.ModId}:{type.FullName}.{prop.Name} (Property)", violations);
                    }

                    foreach (MethodDefinition method in type.Methods)
                    {
                        CheckQueueTypeRef(method.ReturnType, $"{spec.ModId}:{method.FullName} (ReturnType)", violations);

                        foreach (ParameterDefinition param in method.Parameters)
                        {
                            CheckQueueTypeRef(param.ParameterType, $"{spec.ModId}:{method.FullName} (Param {param.Name})", violations);
                        }

                        if (!method.HasBody) continue;

                        foreach (VariableDefinition local in method.Body.Variables)
                        {
                            CheckQueueTypeRef(local.VariableType, $"{spec.ModId}:{method.FullName} (Local {local.Index})", violations);
                        }

                        foreach (Instruction instr in method.Body.Instructions)
                        {
                            switch (instr.Operand)
                            {
                                case TypeReference tr:
                                    CheckQueueTypeRef(tr, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    break;
                                case GenericInstanceMethod gim:
                                    CheckQueueTypeRef(gim.DeclaringType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    CheckQueueTypeRef(gim.ReturnType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    foreach (TypeReference ga in gim.GenericArguments)
                                    {
                                        CheckQueueTypeRef(ga, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4} (GenericArg)", violations);
                                    }
                                    break;
                                case MethodReference mr:
                                    CheckQueueTypeRef(mr.DeclaringType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    CheckQueueTypeRef(mr.ReturnType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    foreach (ParameterDefinition mp in mr.Parameters)
                                    {
                                        CheckQueueTypeRef(mp.ParameterType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4} (CallParam)", violations);
                                    }
                                    break;
                                case FieldReference fr:
                                    CheckQueueTypeRef(fr.DeclaringType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    CheckQueueTypeRef(fr.FieldType, $"{spec.ModId}:{method.FullName} IL_{instr.Offset:X4}", violations);
                                    break;
                            }
                        }
                    }
                }
            }

            Assert.True(
                violations.Count == 0,
                "Zero System.Collections.Generic.Queue<T> invariant failed in Flood/Deathrun:\n" +
                string.Join("\n", violations));
        }

        // -----------------------------------------------------------------
        // 5. Zero Time.timeScale Mutation Gate (All 5 Mod DLLs)
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant05_ZeroTimeScaleMutationAcrossAllFiveModDlls()
        {
            string root = LocateWorkspaceRoot();
            var violations = new List<string>();

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                Assert.True(File.Exists(dllPath), $"{spec.ModId}: Compiled Release DLL missing at {dllPath}");

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                {
                    if (!method.HasBody) continue;

                    foreach (Instruction instr in method.Body.Instructions)
                    {
                        if (instr.Operand is MethodReference mr &&
                            mr.DeclaringType?.FullName == "UnityEngine.Time" &&
                            mr.Name == "set_timeScale")
                        {
                            violations.Add(
                                $"{spec.ModId}: Forbidden UnityEngine.Time::set_timeScale call in {method.FullName} at IL_{instr.Offset:X4}.");
                        }
                    }
                }
            }

            Assert.True(
                violations.Count == 0,
                "Zero UnityEngine.Time::set_timeScale mutation gate failed:\n" +
                string.Join("\n", violations));
        }

        // -----------------------------------------------------------------
        // 6. Zero GameObject.CreatePrimitive Across All 5 Mod DLLs
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant06_ZeroGameObjectCreatePrimitiveAcrossAllFiveModDlls()
        {
            string root = LocateWorkspaceRoot();
            var violations = new List<string>();

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                Assert.True(File.Exists(dllPath), $"{spec.ModId}: Compiled Release DLL missing at {dllPath}");

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                foreach (MethodDefinition method in CollectAllMethods(asm.MainModule))
                {
                    if (!method.HasBody) continue;

                    foreach (Instruction instr in method.Body.Instructions)
                    {
                        if (instr.Operand is MethodReference mr &&
                            mr.DeclaringType?.FullName == "UnityEngine.GameObject" &&
                            mr.Name == "CreatePrimitive")
                        {
                            violations.Add(
                                $"{spec.ModId}: Forbidden UnityEngine.GameObject::CreatePrimitive call in {method.FullName} at IL_{instr.Offset:X4}.");
                        }
                    }
                }
            }

            Assert.True(
                violations.Count == 0,
                "Zero UnityEngine.GameObject::CreatePrimitive gate failed across the 5 mod DLLs:\n" +
                string.Join("\n", violations));
        }

        // -----------------------------------------------------------------
        // 7. 24-Model Blender 5.3.1 Manifest + Embedded OBJ/PNG Budget & Winding Audit
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant07_ManifestAndAllFiveDlls_24Models_PassTriBudgetWindingAndPngHeaderAudit()
        {
            string root = LocateWorkspaceRoot();
            string manifestPath = Path.Combine(root, "assets", "custom-models", "manifest.json");
            Assert.True(File.Exists(manifestPath), $"Missing custom-models manifest: {manifestPath}");

            var errors = new List<string>();
            var manifestModelIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

            // Part A: Audit assets/custom-models/manifest.json and referenced on-disk OBJ + PNG files
            using (JsonDocument doc = JsonDocument.Parse(File.ReadAllText(manifestPath, Encoding.UTF8)))
            {
                if (!doc.RootElement.TryGetProperty("models", out JsonElement modelsEl) ||
                    modelsEl.ValueKind != JsonValueKind.Object)
                {
                    errors.Add("manifest.json is missing top-level 'models' object.");
                }
                else
                {
                    foreach (JsonProperty modelProp in modelsEl.EnumerateObject())
                    {
                        string modelId = modelProp.Name;
                        manifestModelIds.Add(modelId);
                        JsonElement entry = modelProp.Value;

                        int manifestTris = entry.TryGetProperty("triangles", out JsonElement trisEl)
                            ? trisEl.GetInt32()
                            : -1;
                        int manifestInv = entry.TryGetProperty("inverted_faces", out JsonElement invEl)
                            ? invEl.GetInt32()
                            : -1;
                        int manifestDeg = entry.TryGetProperty("degenerate_faces", out JsonElement degEl)
                            ? degEl.GetInt32()
                            : 0;

                        if (manifestTris <= 0 || manifestTris > MaxModelTriangles)
                        {
                            errors.Add(
                                $"manifest[{modelId}]: triangles={manifestTris} outside allowed range [1, {MaxModelTriangles}].");
                        }

                        if (manifestInv != 0)
                        {
                            errors.Add($"manifest[{modelId}]: inverted_faces={manifestInv} (must be 0).");
                        }

                        if (manifestDeg != 0)
                        {
                            errors.Add($"manifest[{modelId}]: degenerate_faces={manifestDeg} (must be 0).");
                        }

                        if (!entry.TryGetProperty("files", out JsonElement filesEl) ||
                            filesEl.ValueKind != JsonValueKind.Object)
                        {
                            errors.Add($"manifest[{modelId}]: missing 'files' object.");
                            continue;
                        }

                        string? relObj = filesEl.TryGetProperty("obj", out JsonElement objEl) ? objEl.GetString() : null;
                        if (string.IsNullOrWhiteSpace(relObj))
                        {
                            errors.Add($"manifest[{modelId}]: missing files.obj path.");
                        }
                        else
                        {
                            string absObj = Path.Combine(root, relObj);
                            if (!File.Exists(absObj))
                            {
                                errors.Add($"manifest[{modelId}]: referenced OBJ missing on disk: {absObj}");
                            }
                            else
                            {
                                ObjAuditResult diskObj = AuditObjText(File.ReadAllText(absObj, Encoding.UTF8));
                                AppendObjAuditErrors($"manifest-disk[{modelId}]", diskObj, errors);
                                if (manifestTris > 0 && diskObj.Triangles != manifestTris)
                                {
                                    errors.Add(
                                        $"manifest-disk[{modelId}]: OBJ triangle count ({diskObj.Triangles}) disagrees with manifest ({manifestTris}).");
                                }
                            }
                        }

                        foreach (string texKey in new[] { "albedo", "normal", "emission" })
                        {
                            string? relPng = filesEl.TryGetProperty(texKey, out JsonElement texEl) ? texEl.GetString() : null;
                            if (string.IsNullOrWhiteSpace(relPng))
                            {
                                errors.Add($"manifest[{modelId}]: missing files.{texKey} path.");
                                continue;
                            }

                            string absPng = Path.Combine(root, relPng);
                            if (!File.Exists(absPng))
                            {
                                errors.Add($"manifest[{modelId}]: referenced {texKey} PNG missing on disk: {absPng}");
                            }
                            else
                            {
                                ValidatePngBytes($"manifest-disk[{modelId}.{texKey}]", File.ReadAllBytes(absPng), errors);
                            }
                        }
                    }

                    if (manifestModelIds.Count != ExpectedManifestModelCount)
                    {
                        errors.Add(
                            $"manifest.json contains {manifestModelIds.Count} models (expected exactly {ExpectedManifestModelCount}).");
                    }
                }
            }

            // Part B: Audit EVERY embedded .obj and .png resource across ALL 5 compiled Release mod DLLs
            var embeddedModelIds = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
            int totalEmbeddedObjs = 0;
            int totalEmbeddedPngs = 0;

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                if (!File.Exists(dllPath))
                {
                    errors.Add($"{spec.ModId}: Compiled Release DLL missing at {dllPath}");
                    continue;
                }

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                List<EmbeddedResource> resources = asm.MainModule.Resources
                    .OfType<EmbeddedResource>()
                    .ToList();

                var pngResourceNames = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

                foreach (EmbeddedResource res in resources)
                {
                    if (res.Name.EndsWith(".png", StringComparison.OrdinalIgnoreCase))
                    {
                        totalEmbeddedPngs++;
                        pngResourceNames.Add(res.Name);
                        byte[] bytes = res.GetResourceData();
                        ValidatePngBytes($"{spec.ModId}:Embedded[{res.Name}]", bytes, errors);
                    }
                }

                foreach (EmbeddedResource res in resources)
                {
                    if (!res.Name.EndsWith(".obj", StringComparison.OrdinalIgnoreCase))
                    {
                        continue;
                    }

                    totalEmbeddedObjs++;
                    string modelStem = ExtractModelIdFromResourceName(res.Name);
                    embeddedModelIds.Add(modelStem);

                    byte[] objBytes = res.GetResourceData();
                    if (objBytes.Length == 0)
                    {
                        errors.Add($"{spec.ModId}:Embedded[{res.Name}] is empty (0 bytes).");
                        continue;
                    }

                    string objText = Encoding.UTF8.GetString(objBytes);
                    ObjAuditResult embeddedObj = AuditObjText(objText);
                    AppendObjAuditErrors($"{spec.ModId}:Embedded[{res.Name}]", embeddedObj, errors);

                    string resourcePrefix = res.Name.Substring(0, res.Name.Length - 4);
                    foreach (string suffix in new[] { "_albedo.png", "_normal.png", "_emission.png" })
                    {
                        string expectedTexRes = resourcePrefix + suffix;
                        if (!pngResourceNames.Contains(expectedTexRes))
                        {
                            errors.Add(
                                $"{spec.ModId}:Embedded[{res.Name}] is missing companion texture resource '{expectedTexRes}'.");
                        }
                    }
                }
            }

            if (totalEmbeddedObjs != ExpectedManifestModelCount)
            {
                errors.Add(
                    $"Expected exactly {ExpectedManifestModelCount} embedded .obj models across all 5 mod DLLs, found {totalEmbeddedObjs}.");
            }

            if (totalEmbeddedPngs == 0)
            {
                errors.Add("Expected embedded .png resources across the 5 mod DLLs, found 0.");
            }

            foreach (string manifestId in manifestModelIds)
            {
                if (!embeddedModelIds.Contains(manifestId))
                {
                    errors.Add(
                        $"Manifest model '{manifestId}' is not embedded as an .obj resource in any of the 5 compiled mod DLLs.");
                }
            }

            Assert.True(
                errors.Count == 0,
                "24-model Blender 5.3.1 manifest & embedded OBJ/PNG audit failed:\n" +
                string.Join("\n", errors));
        }

        // -----------------------------------------------------------------
        // 8. Round 9 Tactical Radar Medallion & Vanilla Wind Marker Audit
        // -----------------------------------------------------------------

        private sealed record TacticalRadarSpec(
            string ModId,
            string RelativeDllPath,
            string RadarTypeName);

        private static readonly TacticalRadarSpec[] FourTacticalRadars =
        {
            new TacticalRadarSpec(
                ModId: "PropHunt",
                RelativeDllPath: "valheim-prop-hunt/src/ValheimPropHunt/bin/Release/net48/ValheimPropHunt.dll",
                RadarTypeName: "PropHuntTacticalRadar"),
            new TacticalRadarSpec(
                ModId: "TTT",
                RelativeDllPath: "valheim-ttt/src/ValheimTTT/bin/Release/net48/ValheimTTT.dll",
                RadarTypeName: "TttTacticalRadar"),
            new TacticalRadarSpec(
                ModId: "Flood",
                RelativeDllPath: "valheim-flood/src/ValheimFlood/bin/Release/net48/ValheimFlood.dll",
                RadarTypeName: "FloodTacticalRadar"),
            new TacticalRadarSpec(
                ModId: "Deathrun",
                RelativeDllPath: "valheim-deathrun/src/ValheimDeathrun/bin/Release/net48/ValheimDeathrun.dll",
                RadarTypeName: "DeathrunTacticalRadar")
        };

        [Fact]
        public void Invariant08_AllFourTacticalRadars_UseTransparentCircularMedallionAndHideVanillaWindMarker()
        {
            const int FilterModeBilinear = 1; // UnityEngine.FilterMode.Bilinear == 1 (ldc.i4.1)

            string root = LocateWorkspaceRoot();
            var errors = new List<string>();

            // When Valheim 1.0 assembly_valheim.dll is present, statically verify Minimap::m_windMarker
            // exists via Mono.Cecil (never System.Reflection).
            string valheimDll = Path.Combine(root, ".valheim-server", "valheim_server_Data", "Managed", "assembly_valheim.dll");
            if (File.Exists(valheimDll))
            {
                using AssemblyDefinition gameAsm = ReadAssemblyMetadataOnly(valheimDll);
                TypeDefinition? minimapType = CollectAllTypes(gameAsm.MainModule)
                    .FirstOrDefault(t => t.FullName == "Minimap");
                if (minimapType == null)
                {
                    errors.Add("Valheim 1.0 assembly_valheim.dll is missing type 'Minimap'.");
                }
                else if (!minimapType.Fields.Any(f => f.Name == "m_windMarker"))
                {
                    errors.Add("Valheim 1.0 Minimap is missing field 'm_windMarker'.");
                }
            }

            foreach (TacticalRadarSpec spec in FourTacticalRadars)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                if (!File.Exists(dllPath))
                {
                    errors.Add($"{spec.ModId}: Compiled Release DLL missing at {dllPath}");
                    continue;
                }

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                TypeDefinition? radarType = CollectAllTypes(asm.MainModule)
                    .FirstOrDefault(t => t.Name == spec.RadarTypeName);
                if (radarType == null)
                {
                    errors.Add($"{spec.ModId}: Tactical radar type '{spec.RadarTypeName}' not found in {dllPath}.");
                    continue;
                }

                MethodDefinition? updateRadar = radarType.Methods
                    .FirstOrDefault(m => m.Name == "UpdateRadar" && m.HasBody);
                MethodDefinition? ensureSwap = radarType.Methods
                    .FirstOrDefault(m => m.Name == "EnsureRadarTextureAndSwap" && m.HasBody);
                MethodDefinition? restoreMap = radarType.Methods
                    .FirstOrDefault(m => m.Name == "RestoreOriginalMap" && m.HasBody);

                if (updateRadar == null)
                {
                    errors.Add($"{spec.ModId}: {radarType.FullName} is missing UpdateRadar() method body.");
                }

                if (ensureSwap == null)
                {
                    errors.Add($"{spec.ModId}: {radarType.FullName} is missing EnsureRadarTextureAndSwap() method body.");
                }

                if (restoreMap == null)
                {
                    errors.Add($"{spec.ModId}: {radarType.FullName} is missing RestoreOriginalMap() method body.");
                }

                // 1a. Verify swap/suppress path (UpdateRadar + EnsureRadarTextureAndSwap, excluding
                // RestoreOriginalMap & Dispose) references Minimap::m_windMarker to hide the stray wind arrow.
                var excludedFromSwapWalk = new HashSet<string>(
                    radarType.Methods
                        .Where(m => m.Name == "RestoreOriginalMap" || m.Name == "Dispose")
                        .Select(m => m.FullName),
                    StringComparer.Ordinal);

                var swapSuppressMethods = new List<MethodDefinition>();
                if (updateRadar != null)
                {
                    swapSuppressMethods.AddRange(
                        CollectReachableMethods(asm.MainModule, updateRadar, excludedFromSwapWalk));
                }
                else if (ensureSwap != null)
                {
                    swapSuppressMethods.AddRange(
                        CollectReachableMethods(asm.MainModule, ensureSwap, excludedFromSwapWalk));
                }

                bool hidesWindMarkerOnSwap = swapSuppressMethods.Any(m =>
                    ReferencesField(m, "Minimap", "m_windMarker"));
                if (!hidesWindMarkerOnSwap)
                {
                    errors.Add(
                        $"{spec.ModId}: {radarType.FullName} swap/suppress path (UpdateRadar/EnsureRadarTextureAndSwap) " +
                        "does not reference Minimap::m_windMarker to hide the vanilla wind arrow during matches.");
                }

                // 1b. Verify RestoreOriginalMap() (and any intra-module restore helper it calls)
                // references Minimap::m_windMarker so the wind arrow is cleanly restored after matches.
                if (restoreMap != null)
                {
                    List<MethodDefinition> restoreMethods = CollectReachableMethods(asm.MainModule, restoreMap);
                    bool restoresWindMarker = restoreMethods.Any(m =>
                        ReferencesField(m, "Minimap", "m_windMarker"));
                    if (!restoresWindMarker)
                    {
                        errors.Add(
                            $"{spec.ModId}: {radarType.FullName}::RestoreOriginalMap() does not reference " +
                            "Minimap::m_windMarker to restore the vanilla wind arrow after matches.");
                    }
                }

                // 2. Verify radar texture sets FilterMode.Bilinear (Texture::set_filterMode with ldc.i4.1)
                // and does not set any non-Bilinear filter mode (e.g. legacy FilterMode.Point / ldc.i4.0).
                if (ensureSwap != null)
                {
                    List<MethodDefinition> ensureMethods = CollectReachableMethods(
                        asm.MainModule,
                        ensureSwap,
                        excludedFromSwapWalk);
                    bool setsBilinear = false;

                    foreach (MethodDefinition method in ensureMethods)
                    {
                        foreach (int? filterVal in FindSetFilterModeArguments(method))
                        {
                            if (filterVal == FilterModeBilinear)
                            {
                                setsBilinear = true;
                            }
                            else
                            {
                                errors.Add(
                                    $"{spec.ModId}: {method.FullName} calls Texture::set_filterMode with " +
                                    $"{(filterVal.HasValue ? filterVal.Value.ToString(CultureInfo.InvariantCulture) : "non-constant")} " +
                                    "(expected FilterMode.Bilinear = 1 / ldc.i4.1).");
                            }
                        }
                    }

                    if (!setsBilinear)
                    {
                        errors.Add(
                            $"{spec.ModId}: {radarType.FullName}::EnsureRadarTextureAndSwap() does not set " +
                            "FilterMode.Bilinear (Texture::set_filterMode with ldc.i4.1) on its radar texture.");
                    }
                }

                // 3. Verify zero direct `new Texture2D(...)` allocations in UpdateRadar (lazy texture
                // creation must remain strictly inside EnsureRadarTextureAndSwap).
                if (updateRadar != null && AllocatesTypeDirectly(updateRadar, "UnityEngine.Texture2D"))
                {
                    errors.Add(
                        $"{spec.ModId}: {radarType.FullName}::UpdateRadar() directly allocates new Texture2D — " +
                        "texture creation must stay strictly inside EnsureRadarTextureAndSwap() lazy init.");
                }

                if (ensureSwap != null && !AllocatesTypeDirectly(ensureSwap, "UnityEngine.Texture2D"))
                {
                    errors.Add(
                        $"{spec.ModId}: {radarType.FullName}::EnsureRadarTextureAndSwap() does not lazily allocate " +
                        "UnityEngine.Texture2D.");
                }

                MethodDefinition? renderRadarFrame = radarType.Methods
                    .FirstOrDefault(m => m.Name == "RenderRadarFrame" && m.HasBody);
                if (renderRadarFrame != null && AllocatesTypeDirectly(renderRadarFrame, "UnityEngine.Texture2D"))
                {
                    errors.Add(
                        $"{spec.ModId}: {radarType.FullName}::RenderRadarFrame() directly allocates new Texture2D " +
                        "(per-frame texture allocation forbidden).");
                }
            }

            Assert.True(
                errors.Count == 0,
                "Round 9 tactical radar medallion & vanilla wind-marker invariant audit failed:\n" +
                string.Join("\n", errors));
        }

        // -----------------------------------------------------------------
        // 9. Round 11 Monumental Loki Pedestal, 3-Method Hoverables & Animated Components Audit
        // -----------------------------------------------------------------

        [Fact]
        public void Invariant09_MonumentalLokiPedestalAndThreeMethodHoverablesAcrossAllFiveMods()
        {
            const string PedestalModelId = "deathrun_loki_pedestal";
            const double MinMonumentalHeightY = 1.95;
            const double MinProtrudingLeverX = 1.05;
            const int MinPedestalTriangles = 700;

            string root = LocateWorkspaceRoot();
            var errors = new List<string>();
            int totalHoverableTypesAudited = 0;

            var requiredTypesByMod = new Dictionary<string, string[]>(StringComparer.Ordinal)
            {
                ["Deathrun"] = new[] { "LokiPedestalVisualAnimator", "PendulumAxeSwingAnimator" },
                ["TTT"] = new[] { "TttAstrolabeAnimator", "TttBloodOathInteractable" },
                ["Flood"] = new[] { "FloodDeckBallistaAnimator" }
            };

            string[] requiredHoverableMethods = { "GetHoverText", "GetHoverName", "GetHoverOffset" };

            // Part 1 & Part 3: Scan ALL 5 compiled Release mod DLLs with Mono.Cecil (zero System.Reflection loads)
            bool foundEmbeddedPedestalObj = false;

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                if (!File.Exists(dllPath))
                {
                    errors.Add($"{spec.ModId}: Compiled Release DLL missing at {dllPath}");
                    continue;
                }

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                List<TypeDefinition> allTypes = CollectAllTypes(asm.MainModule);
                var typesByFullName = new Dictionary<string, TypeDefinition>(StringComparer.Ordinal);
                foreach (TypeDefinition t in allTypes)
                {
                    typesByFullName[t.FullName] = t;
                }

                // 1. Audit every TypeDefinition implementing Valheim 1.0's 3-method Hoverable interface
                foreach (TypeDefinition type in allTypes)
                {
                    if (type.IsInterface || !type.HasInterfaces)
                    {
                        continue;
                    }

                    bool implementsHoverable = type.Interfaces.Any(ii =>
                        string.Equals(ii.InterfaceType?.Name, "Hoverable", StringComparison.Ordinal));
                    if (!implementsHoverable)
                    {
                        continue;
                    }

                    totalHoverableTypesAudited++;

                    foreach (string requiredMethod in requiredHoverableMethods)
                    {
                        if (!TypeImplementsZeroArgMethodInModule(type, requiredMethod, typesByFullName))
                        {
                            errors.Add(
                                $"{spec.ModId}: Hoverable type '{type.FullName}' is missing Valheim 1.0 method '{requiredMethod}()'.");
                        }
                    }
                }

                // 2B. Audit embedded deathrun_loki_pedestal.obj inside ValheimDeathrun.dll
                if (string.Equals(spec.ModId, "Deathrun", StringComparison.Ordinal))
                {
                    EmbeddedResource? pedestalRes = asm.MainModule.Resources
                        .OfType<EmbeddedResource>()
                        .FirstOrDefault(r =>
                            r.Name.EndsWith(".obj", StringComparison.OrdinalIgnoreCase) &&
                            string.Equals(
                                ExtractModelIdFromResourceName(r.Name),
                                PedestalModelId,
                                StringComparison.OrdinalIgnoreCase));

                    if (pedestalRes == null)
                    {
                        errors.Add("Deathrun: Missing embedded 'deathrun_loki_pedestal.obj' resource in ValheimDeathrun.dll.");
                    }
                    else
                    {
                        foundEmbeddedPedestalObj = true;
                        byte[] objBytes = pedestalRes.GetResourceData();
                        if (objBytes.Length == 0)
                        {
                            errors.Add($"Deathrun:Embedded[{pedestalRes.Name}] is empty (0 bytes).");
                        }
                        else
                        {
                            ObjAuditResult embeddedObj = AuditObjText(Encoding.UTF8.GetString(objBytes));
                            AppendMonumentalPedestalErrors(
                                $"Deathrun:Embedded[{pedestalRes.Name}]",
                                embeddedObj,
                                MinMonumentalHeightY,
                                MinProtrudingLeverX,
                                MinPedestalTriangles,
                                errors);
                        }
                    }
                }

                // 3. Verify required animated/interactive component types exist in Deathrun, TTT, and Flood DLLs
                if (requiredTypesByMod.TryGetValue(spec.ModId, out string[]? requiredTypeNames))
                {
                    foreach (string requiredTypeName in requiredTypeNames)
                    {
                        bool exists = allTypes.Any(t => string.Equals(t.Name, requiredTypeName, StringComparison.Ordinal));
                        if (!exists)
                        {
                            errors.Add(
                                $"{spec.ModId}: Required component type '{requiredTypeName}' not found in {spec.RelativeDllPath}.");
                        }
                    }
                }
            }

            if (totalHoverableTypesAudited == 0)
            {
                errors.Add("Expected at least one Hoverable implementation across AllFiveMods, found 0.");
            }

            if (!foundEmbeddedPedestalObj)
            {
                errors.Add("Did not audit embedded deathrun_loki_pedestal.obj inside ValheimDeathrun.dll.");
            }

            // Part 2A: Audit deathrun_loki_pedestal.obj in assets/custom-models/manifest.json and on disk
            string manifestPath = Path.Combine(root, "assets", "custom-models", "manifest.json");
            if (!File.Exists(manifestPath))
            {
                errors.Add($"Missing custom-models manifest: {manifestPath}");
            }
            else
            {
                using JsonDocument doc = JsonDocument.Parse(File.ReadAllText(manifestPath, Encoding.UTF8));
                if (!doc.RootElement.TryGetProperty("models", out JsonElement modelsEl) ||
                    modelsEl.ValueKind != JsonValueKind.Object ||
                    !modelsEl.TryGetProperty(PedestalModelId, out JsonElement pedestalEl))
                {
                    errors.Add($"manifest.json is missing models['{PedestalModelId}'].");
                }
                else
                {
                    int manifestTris = pedestalEl.TryGetProperty("triangles", out JsonElement trisEl)
                        ? trisEl.GetInt32()
                        : -1;
                    int manifestInv = pedestalEl.TryGetProperty("inverted_faces", out JsonElement invEl)
                        ? invEl.GetInt32()
                        : -1;
                    int manifestDeg = pedestalEl.TryGetProperty("degenerate_faces", out JsonElement degEl)
                        ? degEl.GetInt32()
                        : -1;

                    if (manifestTris < MinPedestalTriangles || manifestTris > MaxModelTriangles)
                    {
                        errors.Add(
                            $"manifest[{PedestalModelId}]: triangles={manifestTris} outside required monumental range [{MinPedestalTriangles}, {MaxModelTriangles}].");
                    }

                    if (manifestInv != 0)
                    {
                        errors.Add($"manifest[{PedestalModelId}]: inverted_faces={manifestInv} (must be 0).");
                    }

                    if (manifestDeg != 0)
                    {
                        errors.Add($"manifest[{PedestalModelId}]: degenerate_faces={manifestDeg} (must be 0).");
                    }

                    if (pedestalEl.TryGetProperty("bounds_max", out JsonElement boundsMaxEl) &&
                        boundsMaxEl.ValueKind == JsonValueKind.Array &&
                        boundsMaxEl.GetArrayLength() >= 2)
                    {
                        double manifestMaxX = boundsMaxEl[0].GetDouble();
                        double manifestMaxY = boundsMaxEl[1].GetDouble();
                        if (manifestMaxY < MinMonumentalHeightY)
                        {
                            errors.Add(
                                $"manifest[{PedestalModelId}]: bounds_max.Y={manifestMaxY:F4}m < required monumental height {MinMonumentalHeightY:F2}m.");
                        }

                        if (manifestMaxX < MinProtrudingLeverX)
                        {
                            errors.Add(
                                $"manifest[{PedestalModelId}]: bounds_max.X={manifestMaxX:F4}m < required protruding 3D lever reach {MinProtrudingLeverX:F2}m.");
                        }
                    }
                    else
                    {
                        errors.Add($"manifest[{PedestalModelId}]: missing or invalid bounds_max array.");
                    }

                    string? relObj = pedestalEl.TryGetProperty("files", out JsonElement filesEl) &&
                                     filesEl.ValueKind == JsonValueKind.Object &&
                                     filesEl.TryGetProperty("obj", out JsonElement objEl)
                        ? objEl.GetString()
                        : null;

                    if (string.IsNullOrWhiteSpace(relObj))
                    {
                        errors.Add($"manifest[{PedestalModelId}]: missing files.obj path.");
                    }
                    else
                    {
                        string absObj = Path.Combine(root, relObj);
                        if (!File.Exists(absObj))
                        {
                            errors.Add($"manifest[{PedestalModelId}]: referenced OBJ missing on disk: {absObj}");
                        }
                        else
                        {
                            ObjAuditResult diskObj = AuditObjText(File.ReadAllText(absObj, Encoding.UTF8));
                            AppendMonumentalPedestalErrors(
                                $"manifest-disk[{PedestalModelId}]",
                                diskObj,
                                MinMonumentalHeightY,
                                MinProtrudingLeverX,
                                MinPedestalTriangles,
                                errors);
                        }
                    }
                }
            }

            Assert.True(
                errors.Count == 0,
                "Round 11 monumental Loki pedestal, 3-method Hoverable & animated component invariant audit failed:\n" +
                string.Join("\n", errors));
        }

        private static bool TypeImplementsZeroArgMethodInModule(
            TypeDefinition startType,
            string methodName,
            Dictionary<string, TypeDefinition> typesByFullName)
        {
            TypeDefinition? current = startType;
            var visited = new HashSet<string>(StringComparer.Ordinal);
            while (current != null && visited.Add(current.FullName))
            {
                bool hasMethod = current.Methods.Any(m =>
                    !m.IsStatic &&
                    m.Parameters.Count == 0 &&
                    (string.Equals(m.Name, methodName, StringComparison.Ordinal) ||
                     m.Name.EndsWith("." + methodName, StringComparison.Ordinal)));
                if (hasMethod)
                {
                    return true;
                }

                string? baseFullName = current.BaseType?.FullName;
                if (baseFullName != null && typesByFullName.TryGetValue(baseFullName, out TypeDefinition? baseDef))
                {
                    current = baseDef;
                }
                else
                {
                    current = null;
                }
            }

            return false;
        }

        private static void AppendMonumentalPedestalErrors(
            string label,
            ObjAuditResult res,
            double minHeightY,
            double minLeverX,
            int minTriangles,
            List<string> errors)
        {
            AppendObjAuditErrors(label, res, errors);

            if (res.Triangles < minTriangles || res.Triangles > MaxModelTriangles)
            {
                errors.Add(
                    $"{label}: triangles={res.Triangles} outside required monumental pedestal range [{minTriangles}, {MaxModelTriangles}].");
            }

            if (res.MaxY < minHeightY)
            {
                errors.Add(
                    $"{label}: MaxY={res.MaxY:F4}m < required monumental above-ground height {minHeightY:F2}m (~2.04m).");
            }

            if (res.MaxX < minLeverX)
            {
                errors.Add(
                    $"{label}: MaxX={res.MaxX:F4}m < required protruding 3D lever reach {minLeverX:F2}m.");
            }
        }

        // -----------------------------------------------------------------
        // 10. Zero Renderer.material/materials Leaks, Hoverable $KEY_ Localization & Key-Formatting Audit
        // -----------------------------------------------------------------

        private static readonly HashSet<string> ForbiddenRendererMaterialMethods = new HashSet<string>(StringComparer.Ordinal)
        {
            "get_material",
            "set_material",
            "get_materials",
            "set_materials"
        };

        private static readonly Dictionary<string, string> PrimaryConfigTypeByMod = new Dictionary<string, string>(StringComparer.Ordinal)
        {
            ["PropHunt"] = "PropHuntConfig",
            ["TTT"] = "TttConfig",
            ["Flood"] = "FloodConfig",
            ["Deathrun"] = "DeathrunConfig",
            ["PartyHub"] = "PartyHubConfig"
        };

        [Fact]
        public void Invariant10_ZeroRendererMaterialInstanceLeaksAndHoverableLocalizationAcrossAllFiveMods()
        {
            string root = LocateWorkspaceRoot();
            var errors = new List<string>();
            bool foundDeathrunCourseManager = false;
            int totalHoverablesAudited = 0;

            foreach (ModDllSpec spec in AllFiveMods)
            {
                string dllPath = Path.Combine(root, spec.RelativeDllPath);
                if (!File.Exists(dllPath))
                {
                    errors.Add($"{spec.ModId}: Compiled Release DLL missing at {dllPath}");
                    continue;
                }

                using AssemblyDefinition asm = ReadAssemblyMetadataOnly(dllPath);
                string assemblyName = asm.Name?.Name ?? spec.ModId;
                List<TypeDefinition> allTypes = CollectAllTypes(asm.MainModule);

                var typesByFullName = new Dictionary<string, TypeDefinition>(StringComparer.Ordinal);
                var methodsBySignature = new Dictionary<string, MethodDefinition>(StringComparer.Ordinal);
                foreach (TypeDefinition t in allTypes)
                {
                    typesByFullName[t.FullName] = t;
                    foreach (MethodDefinition m in t.Methods)
                    {
                        methodsBySignature[m.FullName] = m;
                    }
                }

                // 1. Zero UnityEngine.Renderer.material / materials instance leaks in Update/LateUpdate
                //    across all 5 mods AND in ALL methods of DeathrunCourseManager.
                foreach (TypeDefinition type in allTypes)
                {
                    bool isDeathrunCourseManager = IsWithinTypeName(type, "DeathrunCourseManager");
                    if (string.Equals(type.Name, "DeathrunCourseManager", StringComparison.Ordinal))
                    {
                        foundDeathrunCourseManager = true;
                    }

                    foreach (MethodDefinition method in type.Methods)
                    {
                        if (!method.HasBody) continue;

                        bool isHotLifecycleMethod =
                            string.Equals(method.Name, "Update", StringComparison.Ordinal) ||
                            string.Equals(method.Name, "LateUpdate", StringComparison.Ordinal);

                        if (!isHotLifecycleMethod && !isDeathrunCourseManager)
                        {
                            continue;
                        }

                        foreach (Instruction instr in method.Body.Instructions)
                        {
                            if ((instr.OpCode.Code == Code.Call || instr.OpCode.Code == Code.Callvirt) &&
                                instr.Operand is MethodReference mr &&
                                IsForbiddenRendererMaterialCall(mr))
                            {
                                errors.Add(
                                    $"{assemblyName} :: {type.FullName}::{method.Name} invokes forbidden " +
                                    $"{mr.DeclaringType?.FullName}::{mr.Name} at IL_{instr.Offset:X4} " +
                                    "(creates leaked Unity Material instance; use sharedMaterial or MaterialPropertyBlock).");
                            }
                        }
                    }
                }

                // 2. Hoverable $KEY_ localization enforcement:
                //    Every non-abstract Hoverable whose GetHoverText() (including 1-hop intra-module helpers)
                //    emits a "$KEY_" token MUST invoke Localization::Localize(System.String).
                foreach (TypeDefinition type in allTypes)
                {
                    if (type.IsInterface || type.IsAbstract || !type.HasInterfaces)
                    {
                        continue;
                    }

                    bool implementsHoverable = type.Interfaces.Any(ii =>
                        string.Equals(ii.InterfaceType?.Name, "Hoverable", StringComparison.Ordinal));
                    if (!implementsHoverable)
                    {
                        continue;
                    }

                    totalHoverablesAudited++;
                    MethodDefinition? getHoverText = FindZeroArgMethodInModule(type, "GetHoverText", typesByFullName);
                    if (getHoverText == null || !getHoverText.HasBody)
                    {
                        errors.Add(
                            $"{assemblyName} :: {type.FullName}::GetHoverText is missing a method body.");
                        continue;
                    }

                    List<MethodDefinition> oneHopMethods = CollectOneHopIntraModuleMethods(getHoverText, methodsBySignature);
                    bool usesKeyToken = oneHopMethods.Any(ContainsKeyTokenLiteral);
                    if (!usesKeyToken)
                    {
                        continue;
                    }

                    List<MethodDefinition> reachableMethods = CollectReachableMethods(asm.MainModule, getHoverText);
                    bool callsLocalize = reachableMethods.Any(CallsLocalizationLocalizeString);
                    if (!callsLocalize)
                    {
                        errors.Add(
                            $"{assemblyName} :: {type.FullName}::{getHoverText.Name} emits raw '$KEY_' token " +
                            "without invoking Localization::Localize(System.String).");
                    }
                }

                // 3. Suite-wide Config & dynamic key-formatting purity sanity check.
                if (PrimaryConfigTypeByMod.TryGetValue(spec.ModId, out string? primaryConfigName))
                {
                    TypeDefinition? configType = allTypes.FirstOrDefault(t =>
                        string.Equals(t.Name, primaryConfigName, StringComparison.Ordinal));
                    if (configType == null)
                    {
                        errors.Add(
                            $"{assemblyName} :: Missing expected primary config type '{primaryConfigName}'.");
                    }
                    else
                    {
                        bool exposesKeyCodeConfig = TypeExposesKeyCodeConfigMember(configType);
                        if (!exposesKeyCodeConfig)
                        {
                            errors.Add(
                                $"{assemblyName} :: {configType.FullName} does not expose any UnityEngine.KeyCode config binding.");
                        }

                        bool hasConfigKeyLabel = configType.Properties.Any(p =>
                            p.Name.EndsWith("KeyLabel", StringComparison.Ordinal));
                        bool hasFormatKeyCodeInAssembly = allTypes.Any(t =>
                            t.Methods.Any(IsFormatKeyCodeMethod));
                        bool hasPartyHubMenuKeyHelper =
                            string.Equals(spec.ModId, "PartyHub", StringComparison.Ordinal) &&
                            allTypes.Any(t =>
                                t.Methods.Any(m => string.Equals(m.Name, "ResolveMenuKey", StringComparison.Ordinal)) ||
                                t.Fields.Any(f => f.Name.EndsWith("KeyLabel", StringComparison.Ordinal)) ||
                                t.Properties.Any(p => p.Name.EndsWith("KeyLabel", StringComparison.Ordinal)));

                        if (!hasFormatKeyCodeInAssembly && !hasConfigKeyLabel && !hasPartyHubMenuKeyHelper)
                        {
                            errors.Add(
                                $"{assemblyName} :: Missing dynamic key-formatting helper (FormatKeyCode(KeyCode) method " +
                                $"or *KeyLabel property on {configType.FullName}).");
                        }
                    }
                }
            }

            if (!foundDeathrunCourseManager)
            {
                errors.Add("Did not locate DeathrunCourseManager in ValheimDeathrun.dll during Renderer.material leak audit.");
            }

            if (totalHoverablesAudited == 0)
            {
                errors.Add("Expected at least one non-abstract Hoverable implementation across AllFiveMods, found 0.");
            }

            Assert.True(
                errors.Count == 0,
                "Invariant 10 (Zero Renderer.material/materials leaks, Hoverable $KEY_ localization & key-formatting audit) failed:\n" +
                string.Join("\n", errors));
        }

        private static bool IsWithinTypeName(TypeDefinition type, string targetTypeName)
        {
            TypeDefinition? current = type;
            while (current != null)
            {
                if (string.Equals(current.Name, targetTypeName, StringComparison.Ordinal))
                {
                    return true;
                }

                current = current.DeclaringType;
            }

            return false;
        }

        private static bool IsForbiddenRendererMaterialCall(MethodReference mr)
        {
            if (!string.Equals(mr.DeclaringType?.FullName, "UnityEngine.Renderer", StringComparison.Ordinal))
            {
                return false;
            }

            if (!ForbiddenRendererMaterialMethods.Contains(mr.Name))
            {
                return false;
            }

            return mr.Name switch
            {
                "get_material" => mr.Parameters.Count == 0,
                "set_material" => mr.Parameters.Count == 1 &&
                                  string.Equals(mr.Parameters[0].ParameterType?.FullName, "UnityEngine.Material", StringComparison.Ordinal),
                "get_materials" => mr.Parameters.Count == 0,
                "set_materials" => mr.Parameters.Count == 1 &&
                                   string.Equals(mr.Parameters[0].ParameterType?.FullName, "UnityEngine.Material[]", StringComparison.Ordinal),
                _ => false
            };
        }

        private static MethodDefinition? FindZeroArgMethodInModule(
            TypeDefinition startType,
            string methodName,
            Dictionary<string, TypeDefinition> typesByFullName)
        {
            TypeDefinition? current = startType;
            var visited = new HashSet<string>(StringComparer.Ordinal);
            while (current != null && visited.Add(current.FullName))
            {
                MethodDefinition? match = current.Methods.FirstOrDefault(m =>
                    !m.IsStatic &&
                    m.Parameters.Count == 0 &&
                    (string.Equals(m.Name, methodName, StringComparison.Ordinal) ||
                     m.Name.EndsWith("." + methodName, StringComparison.Ordinal)));
                if (match != null)
                {
                    return match;
                }

                string? baseFullName = current.BaseType?.FullName;
                if (baseFullName != null && typesByFullName.TryGetValue(baseFullName, out TypeDefinition? baseDef))
                {
                    current = baseDef;
                }
                else
                {
                    current = null;
                }
            }

            return null;
        }

        private static List<MethodDefinition> CollectOneHopIntraModuleMethods(
            MethodDefinition entryMethod,
            Dictionary<string, MethodDefinition> methodsBySignature)
        {
            var result = new List<MethodDefinition> { entryMethod };
            if (!entryMethod.HasBody)
            {
                return result;
            }

            var seen = new HashSet<string>(StringComparer.Ordinal)
            {
                entryMethod.FullName
            };

            foreach (Instruction instr in entryMethod.Body.Instructions)
            {
                if ((instr.OpCode.Code == Code.Call || instr.OpCode.Code == Code.Callvirt) &&
                    instr.Operand is MethodReference mr &&
                    methodsBySignature.TryGetValue(mr.FullName, out MethodDefinition? targetDef) &&
                    seen.Add(targetDef.FullName))
                {
                    result.Add(targetDef);
                }
            }

            return result;
        }

        private static bool ContainsKeyTokenLiteral(MethodDefinition method)
        {
            if (!method.HasBody)
            {
                return false;
            }

            foreach (Instruction instr in method.Body.Instructions)
            {
                if (instr.OpCode.Code == Code.Ldstr &&
                    instr.Operand is string literal &&
                    literal.IndexOf("$KEY_", StringComparison.Ordinal) >= 0)
                {
                    return true;
                }
            }

            return false;
        }

        private static bool CallsLocalizationLocalizeString(MethodDefinition method)
        {
            if (!method.HasBody)
            {
                return false;
            }

            foreach (Instruction instr in method.Body.Instructions)
            {
                if ((instr.OpCode.Code == Code.Call || instr.OpCode.Code == Code.Callvirt) &&
                    instr.Operand is MethodReference mr &&
                    string.Equals(mr.DeclaringType?.Name, "Localization", StringComparison.Ordinal) &&
                    string.Equals(mr.Name, "Localize", StringComparison.Ordinal) &&
                    mr.Parameters.Count == 1 &&
                    string.Equals(mr.Parameters[0].ParameterType?.FullName, "System.String", StringComparison.Ordinal))
                {
                    return true;
                }
            }

            return false;
        }

        private static bool TypeExposesKeyCodeConfigMember(TypeDefinition configType)
        {
            foreach (PropertyDefinition prop in configType.Properties)
            {
                if (TypeRefContainsKeyCode(prop.PropertyType))
                {
                    return true;
                }
            }

            foreach (FieldDefinition field in configType.Fields)
            {
                if (TypeRefContainsKeyCode(field.FieldType))
                {
                    return true;
                }
            }

            return false;
        }

        private static bool TypeRefContainsKeyCode(TypeReference? typeRef)
        {
            if (typeRef == null)
            {
                return false;
            }

            if (string.Equals(typeRef.FullName, "UnityEngine.KeyCode", StringComparison.Ordinal))
            {
                return true;
            }

            if (typeRef is GenericInstanceType git)
            {
                foreach (TypeReference ga in git.GenericArguments)
                {
                    if (TypeRefContainsKeyCode(ga))
                    {
                        return true;
                    }
                }
            }
            else if (typeRef is TypeSpecification spec && spec.ElementType != null && !ReferenceEquals(spec.ElementType, typeRef))
            {
                return TypeRefContainsKeyCode(spec.ElementType);
            }

            return false;
        }

        private static bool IsFormatKeyCodeMethod(MethodDefinition method)
        {
            return string.Equals(method.Name, "FormatKeyCode", StringComparison.Ordinal) &&
                   method.Parameters.Count == 1 &&
                   string.Equals(method.Parameters[0].ParameterType?.FullName, "UnityEngine.KeyCode", StringComparison.Ordinal);
        }

        // -----------------------------------------------------------------
        // Mono.Cecil Static Inspection Helpers (Zero System.Reflection Loads)
        // -----------------------------------------------------------------

        private static string LocateWorkspaceRoot()
        {
            string? dir = AppContext.BaseDirectory;
            while (!string.IsNullOrEmpty(dir))
            {
                if (Directory.Exists(Path.Combine(dir, "valheim-prop-hunt")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-ttt")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-flood")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-deathrun")) &&
                    Directory.Exists(Path.Combine(dir, "valheim-party-hub")))
                {
                    return dir;
                }

                dir = Directory.GetParent(dir)?.FullName;
            }

            throw new DirectoryNotFoundException(
                "Could not locate workspace root containing all 5 mod directories starting from " + AppContext.BaseDirectory);
        }

        private static AssemblyDefinition ReadAssemblyMetadataOnly(string dllPath)
        {
            return AssemblyDefinition.ReadAssembly(dllPath, new ReaderParameters
            {
                ReadSymbols = false,
                ReadingMode = ReadingMode.Deferred
            });
        }

        private static List<TypeDefinition> CollectAllTypes(ModuleDefinition module)
        {
            var result = new List<TypeDefinition>();
            void Visit(TypeDefinition type)
            {
                result.Add(type);
                foreach (TypeDefinition nested in type.NestedTypes)
                {
                    Visit(nested);
                }
            }

            foreach (TypeDefinition type in module.Types)
            {
                Visit(type);
            }

            return result;
        }

        private static IEnumerable<MethodDefinition> CollectAllMethods(ModuleDefinition module)
        {
            foreach (TypeDefinition type in CollectAllTypes(module))
            {
                foreach (MethodDefinition method in type.Methods)
                {
                    yield return method;
                }
            }
        }

        /// <summary>
        /// Walks the intra-module call graph starting from <paramref name="entryMethod"/>
        /// without resolving external assemblies, collecting every reachable callee as "TypeName::MethodName".
        /// </summary>
        private static HashSet<string> CollectTransitiveCalledShortNames(
            ModuleDefinition module,
            MethodDefinition entryMethod)
        {
            var methodsBySignature = new Dictionary<string, MethodDefinition>(StringComparer.Ordinal);
            foreach (MethodDefinition m in CollectAllMethods(module))
            {
                methodsBySignature[m.FullName] = m;
            }

            var visitedFullNames = new HashSet<string>(StringComparer.Ordinal)
            {
                entryMethod.FullName
            };
            var reachableShortNames = new HashSet<string>(StringComparer.Ordinal);
            var work = new Queue<MethodDefinition>();
            work.Enqueue(entryMethod);

            while (work.Count > 0)
            {
                MethodDefinition current = work.Dequeue();
                if (!current.HasBody) continue;

                foreach (Instruction instr in current.Body.Instructions)
                {
                    if (instr.Operand is not MethodReference mr) continue;

                    string declShortName = mr.DeclaringType?.Name ?? string.Empty;
                    reachableShortNames.Add($"{declShortName}::{mr.Name}");

                    // Look up intra-module MethodDefinition by exact FullName (metadata-only, no external Resolve)
                    if (methodsBySignature.TryGetValue(mr.FullName, out MethodDefinition? targetDef) &&
                        visitedFullNames.Add(targetDef.FullName))
                    {
                        work.Enqueue(targetDef);
                    }
                }
            }

            return reachableShortNames;
        }

        private static List<MethodDefinition> FindKeyHintsUpdateHintsPrefixHandlers(ModuleDefinition module)
        {
            var matches = new List<MethodDefinition>();

            foreach (TypeDefinition type in CollectAllTypes(module))
            {
                ExtractHarmonyPatchTarget(type.CustomAttributes, out string? typeTargetType, out string? typeTargetMethod);

                foreach (MethodDefinition method in type.Methods)
                {
                    if (!method.HasBody) continue;

                    ExtractHarmonyPatchTarget(method.CustomAttributes, out string? methodTargetType, out string? methodTargetMethod);

                    string? effectiveTargetType = methodTargetType ?? typeTargetType;
                    string? effectiveTargetMethod = methodTargetMethod ?? typeTargetMethod;

                    if (!IsKeyHintsTypeName(effectiveTargetType) ||
                        !string.Equals(effectiveTargetMethod, "UpdateHints", StringComparison.Ordinal))
                    {
                        continue;
                    }

                    bool isPrefix =
                        method.CustomAttributes.Any(a => a.AttributeType.FullName == "HarmonyLib.HarmonyPrefix") ||
                        string.Equals(method.Name, "Prefix", StringComparison.Ordinal);

                    if (isPrefix)
                    {
                        matches.Add(method);
                    }
                }
            }

            return matches;
        }

        private static void ExtractHarmonyPatchTarget(
            Mono.Collections.Generic.Collection<CustomAttribute> attributes,
            out string? targetTypeName,
            out string? targetMethodName)
        {
            targetTypeName = null;
            targetMethodName = null;

            foreach (CustomAttribute attr in attributes)
            {
                if (attr.AttributeType.FullName != "HarmonyLib.HarmonyPatch")
                {
                    continue;
                }

                // Skip overloads whose constructor signature includes HarmonyLib enums (e.g. MethodType/ArgumentType),
                // because reading enum custom-attribute values forces Mono.Cecil to resolve 0Harmony.dll.
                // KeyHints::UpdateHints patches use (Type, string) or (Type) / (string) constructors only.
                if (attr.Constructor != null &&
                    attr.Constructor.Parameters.Any(p =>
                        p.ParameterType.FullName.StartsWith("HarmonyLib.", StringComparison.Ordinal)))
                {
                    continue;
                }

                foreach (CustomAttributeArgument arg in attr.ConstructorArguments)
                {
                    if (arg.Value is TypeReference tr)
                    {
                        targetTypeName = tr.FullName;
                    }
                    else if (arg.Value is string s && !string.IsNullOrWhiteSpace(s))
                    {
                        targetMethodName = s;
                    }
                }

                foreach (CustomAttributeNamedArgument prop in attr.Properties)
                {
                    if (string.Equals(prop.Name, "declaringType", StringComparison.OrdinalIgnoreCase) &&
                        prop.Argument.Value is TypeReference tr)
                    {
                        targetTypeName = tr.FullName;
                    }
                    else if (string.Equals(prop.Name, "methodName", StringComparison.OrdinalIgnoreCase) &&
                             prop.Argument.Value is string s && !string.IsNullOrWhiteSpace(s))
                    {
                        targetMethodName = s;
                    }
                }
            }
        }

        private static bool IsKeyHintsTypeName(string? typeName)
        {
            return string.Equals(typeName, "KeyHints", StringComparison.Ordinal) ||
                   (typeName != null && typeName.EndsWith(".KeyHints", StringComparison.Ordinal));
        }

        private static bool CallsMethod(MethodDefinition method, string declaringTypeName, string methodName)
        {
            if (!method.HasBody) return false;

            foreach (Instruction instr in method.Body.Instructions)
            {
                if (instr.Operand is MethodReference mr &&
                    mr.DeclaringType?.Name == declaringTypeName &&
                    mr.Name == methodName)
                {
                    return true;
                }
            }

            return false;
        }

        private static List<MethodDefinition> CollectReachableMethods(
            ModuleDefinition module,
            MethodDefinition entryMethod,
            HashSet<string>? excludedFullNames = null)
        {
            var methodsBySignature = new Dictionary<string, MethodDefinition>(StringComparer.Ordinal);
            foreach (MethodDefinition m in CollectAllMethods(module))
            {
                methodsBySignature[m.FullName] = m;
            }

            var visited = new HashSet<string>(StringComparer.Ordinal)
            {
                entryMethod.FullName
            };
            var reachable = new List<MethodDefinition>();
            var work = new Queue<MethodDefinition>();
            work.Enqueue(entryMethod);

            while (work.Count > 0)
            {
                MethodDefinition current = work.Dequeue();
                reachable.Add(current);
                if (!current.HasBody) continue;

                foreach (Instruction instr in current.Body.Instructions)
                {
                    if (instr.Operand is not MethodReference mr) continue;

                    if (excludedFullNames != null && excludedFullNames.Contains(mr.FullName))
                    {
                        continue;
                    }

                    if (methodsBySignature.TryGetValue(mr.FullName, out MethodDefinition? targetDef) &&
                        visited.Add(targetDef.FullName))
                    {
                        work.Enqueue(targetDef);
                    }
                }
            }

            return reachable;
        }

        private static bool ReferencesField(MethodDefinition method, string declaringTypeName, string fieldName)
        {
            if (!method.HasBody) return false;

            foreach (Instruction instr in method.Body.Instructions)
            {
                if (instr.Operand is FieldReference fr &&
                    string.Equals(fr.DeclaringType?.Name, declaringTypeName, StringComparison.Ordinal) &&
                    string.Equals(fr.Name, fieldName, StringComparison.Ordinal))
                {
                    return true;
                }
            }

            return false;
        }

        private static bool AllocatesTypeDirectly(MethodDefinition method, string typeFullName)
        {
            if (!method.HasBody) return false;

            foreach (Instruction instr in method.Body.Instructions)
            {
                if (instr.OpCode.Code == Code.Newobj &&
                    instr.Operand is MethodReference mr &&
                    string.Equals(mr.DeclaringType?.FullName, typeFullName, StringComparison.Ordinal) &&
                    string.Equals(mr.Name, ".ctor", StringComparison.Ordinal))
                {
                    return true;
                }
            }

            return false;
        }

        private static IEnumerable<int?> FindSetFilterModeArguments(MethodDefinition method)
        {
            if (!method.HasBody) yield break;

            foreach (Instruction instr in method.Body.Instructions)
            {
                if ((instr.OpCode.Code == Code.Call || instr.OpCode.Code == Code.Callvirt) &&
                    instr.Operand is MethodReference mr &&
                    (string.Equals(mr.DeclaringType?.FullName, "UnityEngine.Texture", StringComparison.Ordinal) ||
                     string.Equals(mr.DeclaringType?.FullName, "UnityEngine.Texture2D", StringComparison.Ordinal)) &&
                    string.Equals(mr.Name, "set_filterMode", StringComparison.Ordinal))
                {
                    Instruction? prev = instr.Previous;
                    while (prev != null && prev.OpCode.Code == Code.Nop)
                    {
                        prev = prev.Previous;
                    }

                    if (TryGetLdcI4Value(prev, out int filterModeVal))
                    {
                        yield return filterModeVal;
                    }
                    else
                    {
                        yield return null;
                    }
                }
            }
        }

        private static bool TryGetLdcI4Value(Instruction? instr, out int value)
        {
            value = 0;
            if (instr == null) return false;

            switch (instr.OpCode.Code)
            {
                case Code.Ldc_I4_M1: value = -1; return true;
                case Code.Ldc_I4_0: value = 0; return true;
                case Code.Ldc_I4_1: value = 1; return true;
                case Code.Ldc_I4_2: value = 2; return true;
                case Code.Ldc_I4_3: value = 3; return true;
                case Code.Ldc_I4_4: value = 4; return true;
                case Code.Ldc_I4_5: value = 5; return true;
                case Code.Ldc_I4_6: value = 6; return true;
                case Code.Ldc_I4_7: value = 7; return true;
                case Code.Ldc_I4_8: value = 8; return true;
                case Code.Ldc_I4_S when instr.Operand is sbyte sb:
                    value = sb;
                    return true;
                case Code.Ldc_I4 when instr.Operand is int i:
                    value = i;
                    return true;
                default:
                    return false;
            }
        }

        private static void CheckQueueTypeRef(TypeReference? typeRef, string location, List<string> violations)
        {
            if (typeRef == null) return;

            TypeReference element = typeRef.GetElementType();
            if (element.FullName == "System.Collections.Generic.Queue`1" ||
                typeRef.FullName.StartsWith("System.Collections.Generic.Queue`1", StringComparison.Ordinal))
            {
                violations.Add($"{location}: Forbidden reference to '{typeRef.FullName}'.");
            }

            if (typeRef is GenericInstanceType git)
            {
                foreach (TypeReference ga in git.GenericArguments)
                {
                    CheckQueueTypeRef(ga, location + " <GenericArg>", violations);
                }
            }
            else if (typeRef is TypeSpecification spec && spec.ElementType != null && !ReferenceEquals(spec.ElementType, typeRef))
            {
                CheckQueueTypeRef(spec.ElementType, location, violations);
            }
        }

        // -----------------------------------------------------------------
        // OBJ Geometry & PNG Header Audit Helpers
        // -----------------------------------------------------------------

        private sealed record ObjAuditResult(
            int Vertices,
            int Uvs,
            int Normals,
            int Triangles,
            int InvertedFaces,
            int DegenerateFaces,
            int NonUnitNormals,
            int OutOfRangeUvs,
            int InvalidFaceIndices,
            double MinX = 0.0,
            double MaxX = 0.0,
            double MinY = 0.0,
            double MaxY = 0.0,
            double MinZ = 0.0,
            double MaxZ = 0.0);

        private static ObjAuditResult AuditObjText(string objText)
        {
            var vs = new List<(double X, double Y, double Z)>();
            var vts = new List<(double U, double V)>();
            var vns = new List<(double X, double Y, double Z)>();

            int tris = 0;
            int inverted = 0;
            int degenerate = 0;
            int nonUnitNormals = 0;
            int outOfRangeUvs = 0;
            int invalidIndices = 0;
            double minX = double.PositiveInfinity;
            double maxX = double.NegativeInfinity;
            double minY = double.PositiveInfinity;
            double maxY = double.NegativeInfinity;
            double minZ = double.PositiveInfinity;
            double maxZ = double.NegativeInfinity;

            using var reader = new StringReader(objText);
            string? rawLine;
            while ((rawLine = reader.ReadLine()) != null)
            {
                string line = rawLine.Trim();
                if (line.Length < 3 || line[0] == '#') continue;

                if (line.StartsWith("v ", StringComparison.Ordinal))
                {
                    string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
                    if (p.Length >= 4)
                    {
                        double vx = double.Parse(p[1], CultureInfo.InvariantCulture);
                        double vy = double.Parse(p[2], CultureInfo.InvariantCulture);
                        double vz = double.Parse(p[3], CultureInfo.InvariantCulture);
                        if (vx < minX) minX = vx;
                        if (vx > maxX) maxX = vx;
                        if (vy < minY) minY = vy;
                        if (vy > maxY) maxY = vy;
                        if (vz < minZ) minZ = vz;
                        if (vz > maxZ) maxZ = vz;
                        vs.Add((vx, vy, vz));
                    }
                }
                else if (line.StartsWith("vt ", StringComparison.Ordinal))
                {
                    string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
                    if (p.Length >= 3)
                    {
                        double u = double.Parse(p[1], CultureInfo.InvariantCulture);
                        double v = double.Parse(p[2], CultureInfo.InvariantCulture);
                        if (u < -1e-4 || u > 1.0 + 1e-4 || v < -1e-4 || v > 1.0 + 1e-4)
                        {
                            outOfRangeUvs++;
                        }
                        vts.Add((u, v));
                    }
                }
                else if (line.StartsWith("vn ", StringComparison.Ordinal))
                {
                    string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
                    if (p.Length >= 4)
                    {
                        double nx = double.Parse(p[1], CultureInfo.InvariantCulture);
                        double ny = double.Parse(p[2], CultureInfo.InvariantCulture);
                        double nz = double.Parse(p[3], CultureInfo.InvariantCulture);
                        double len = Math.Sqrt(nx * nx + ny * ny + nz * nz);
                        if (Math.Abs(len - 1.0) >= 0.02)
                        {
                            nonUnitNormals++;
                        }
                        vns.Add((nx, ny, nz));
                    }
                }
                else if (line.StartsWith("f ", StringComparison.Ordinal))
                {
                    string[] p = line.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
                    if (p.Length < 4) continue;

                    var faceCorners = new (int V, int Vt, int Vn)[p.Length - 1];
                    bool faceValid = true;
                    for (int i = 1; i < p.Length; i++)
                    {
                        string[] parts = p[i].Split('/');
                        int vi = ParseObjIndex(parts[0], vs.Count);
                        int vti = parts.Length > 1 && parts[1].Length > 0 ? ParseObjIndex(parts[1], vts.Count) : -1;
                        int vni = parts.Length > 2 && parts[2].Length > 0 ? ParseObjIndex(parts[2], vns.Count) : -1;

                        if (vi < 0 || vi >= vs.Count || (vni >= vns.Count))
                        {
                            invalidIndices++;
                            faceValid = false;
                            break;
                        }

                        faceCorners[i - 1] = (vi, vti, vni);
                    }

                    if (!faceValid) continue;

                    for (int k = 1; k < faceCorners.Length - 1; k++)
                    {
                        var c0 = faceCorners[0];
                        var c1 = faceCorners[k];
                        var c2 = faceCorners[k + 1];

                        var p0 = vs[c0.V];
                        var p1 = vs[c1.V];
                        var p2 = vs[c2.V];

                        double e1x = p1.X - p0.X;
                        double e1y = p1.Y - p0.Y;
                        double e1z = p1.Z - p0.Z;
                        double e2x = p2.X - p0.X;
                        double e2y = p2.Y - p0.Y;
                        double e2z = p2.Z - p0.Z;

                        double fnx = e1y * e2z - e1z * e2y;
                        double fny = e1z * e2x - e1x * e2z;
                        double fnz = e1x * e2y - e1y * e2x;

                        double crossMag = Math.Sqrt(fnx * fnx + fny * fny + fnz * fnz);
                        if (crossMag < 1e-10)
                        {
                            degenerate++;
                        }

                        if (c0.Vn >= 0 && c1.Vn >= 0 && c2.Vn >= 0)
                        {
                            var n0 = vns[c0.Vn];
                            var n1 = vns[c1.Vn];
                            var n2 = vns[c2.Vn];
                            double avgX = n0.X + n1.X + n2.X;
                            double avgY = n0.Y + n1.Y + n2.Y;
                            double avgZ = n0.Z + n1.Z + n2.Z;
                            double dot = fnx * avgX + fny * avgY + fnz * avgZ;
                            if (dot <= 0.0)
                            {
                                inverted++;
                            }
                        }

                        tris++;
                    }
                }
            }

            return new ObjAuditResult(
                Vertices: vs.Count,
                Uvs: vts.Count,
                Normals: vns.Count,
                Triangles: tris,
                InvertedFaces: inverted,
                DegenerateFaces: degenerate,
                NonUnitNormals: nonUnitNormals,
                OutOfRangeUvs: outOfRangeUvs,
                InvalidFaceIndices: invalidIndices,
                MinX: vs.Count > 0 ? minX : 0.0,
                MaxX: vs.Count > 0 ? maxX : 0.0,
                MinY: vs.Count > 0 ? minY : 0.0,
                MaxY: vs.Count > 0 ? maxY : 0.0,
                MinZ: vs.Count > 0 ? minZ : 0.0,
                MaxZ: vs.Count > 0 ? maxZ : 0.0);
        }

        private static int ParseObjIndex(string token, int count)
        {
            if (!int.TryParse(token, NumberStyles.Integer, CultureInfo.InvariantCulture, out int idx))
            {
                return -1;
            }

            return idx > 0 ? idx - 1 : count + idx;
        }

        private static void AppendObjAuditErrors(string label, ObjAuditResult res, List<string> errors)
        {
            if (res.Triangles <= 0 || res.Triangles > MaxModelTriangles)
            {
                errors.Add($"{label}: triangles={res.Triangles} outside allowed budget [1, {MaxModelTriangles}].");
            }

            if (res.InvertedFaces != 0)
            {
                errors.Add($"{label}: inverted_faces={res.InvertedFaces} (must be 0).");
            }

            if (res.DegenerateFaces != 0)
            {
                errors.Add($"{label}: degenerate_faces={res.DegenerateFaces} (must be 0).");
            }

            if (res.NonUnitNormals != 0)
            {
                errors.Add($"{label}: {res.NonUnitNormals} non-unit vertex normals.");
            }

            if (res.OutOfRangeUvs != 0)
            {
                errors.Add($"{label}: {res.OutOfRangeUvs} UV coordinates outside [0, 1].");
            }

            if (res.InvalidFaceIndices != 0)
            {
                errors.Add($"{label}: {res.InvalidFaceIndices} out-of-bounds face vertex/normal indices.");
            }
        }

        private static void ValidatePngBytes(string label, byte[] bytes, List<string> errors)
        {
            if (bytes == null || bytes.Length < PngSignature.Length)
            {
                errors.Add($"{label}: PNG is empty or shorter than 8 bytes ({bytes?.Length ?? 0} bytes).");
                return;
            }

            for (int i = 0; i < PngSignature.Length; i++)
            {
                if (bytes[i] != PngSignature[i])
                {
                    errors.Add(
                        $"{label}: Invalid PNG magic header (got {bytes[0]:X2} {bytes[1]:X2} {bytes[2]:X2} {bytes[3]:X2}, " +
                        "expected 89 50 4E 47 0D 0A 1A 0A).");
                    return;
                }
            }
        }

        private static string ExtractModelIdFromResourceName(string resourceName)
        {
            // Resource names look like "ValheimDeathrun.Assets.CustomModels.deathrun_frost_obelisk.obj"
            string withoutExt = resourceName.Substring(0, resourceName.Length - 4);
            int lastDot = withoutExt.LastIndexOf('.');
            return lastDot >= 0 ? withoutExt.Substring(lastDot + 1) : withoutExt;
        }
    }
}
