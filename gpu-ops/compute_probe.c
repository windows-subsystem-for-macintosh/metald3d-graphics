/* SPDX-License-Identifier: GPL-3.0-or-later
 * Minimal ARM64 Linux Vulkan compute probe: enumerate devices, create a
 * logical device on the first one that takes a compute queue, run a storage
 * buffer add (17+25==42), read it back. Usage: compute_probe <shader.spv>
 * Prints one line per physical device, then PROBE_PASS or PROBE_FAIL.
 */
#include <vulkan/vulkan.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define STEP(x) fprintf(stderr, "step: %s\n", x)

/* Decode by numeric value: some VK_DRIVER_ID_* names are absent from the
 * noble (1.3.275) headers, and driverID lives in VkPhysicalDeviceVulkan12Properties. */
static const char *driver_id_name(uint32_t id) {
    switch (id) {
    case 0: return "arm";
    case 1: return "broadcom";
    case 2: return "img-powervr";
    case 3: return "nvidia";
    case 4: return "qualcomm";
    case 5: return "vivante";
    case 6: return "powervr";
    case 7: return "vlv";
    case 8: return "dkb";
    case 9: return "msft";
    case 10: return "imagination";
    case 11: return "amd";
    case 12: return "mesa-vulkan-software(lavapipe/llvmpipe)";
    case 13: return "raw";
    case 14: return "portability";
    case 15: return "moltenvk";
    default: return "unknown";
    }
}

int main(int argc, char **argv) {
    if (argc < 2) { fprintf(stderr, "usage: %s <shader.spv>\n", argv[0]); return 2; }
    setvbuf(stdout, NULL, _IONBF, 0);
    FILE *f = fopen(argv[1], "rb");
    if (!f) { perror("open spv"); return 2; }
    static uint32_t spv[16384];
    size_t n = fread(spv, 4, 16384, f); fclose(f);
    if (n < 5 || spv[0] != 0x07230203u) { fprintf(stderr, "bad spv\n"); return 2; }

    VkApplicationInfo app = {0};
    app.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO;
    app.pApplicationName = "wsm-compute-probe";
    app.apiVersion = VK_API_VERSION_1_0;
    VkInstanceCreateInfo ici = {0};
    ici.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
    ici.pApplicationInfo = &app;
    VkInstance inst;
    if (vkCreateInstance(&ici, NULL, &inst) != VK_SUCCESS) { fprintf(stderr, "no instance\n"); return 1; }

    uint32_t ndev = 0;
    vkEnumeratePhysicalDevices(inst, &ndev, NULL);
    if (!ndev) { printf("PROBE_FAIL no physical devices\n"); return 1; }
    VkPhysicalDevice devs[16];
    if (ndev > 16) ndev = 16;
    vkEnumeratePhysicalDevices(inst, &ndev, devs);
    for (uint32_t i = 0; i < ndev; i++) {
        VkPhysicalDeviceProperties p = {0};
        vkGetPhysicalDeviceProperties(devs[i], &p);
        VkPhysicalDeviceVulkan12Properties p12 = {0};
        p12.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_PROPERTIES;
        VkPhysicalDeviceProperties2 p2 = {0};
        p2.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2;
        p2.pNext = &p12;
        vkGetPhysicalDeviceProperties2(devs[i], &p2);
        printf("dev%u: %s | driverID=%u(%s) driverName=%s api=%u.%u.%u type=%u\n",
               i, p.deviceName, (unsigned)p12.driverID, driver_id_name(p12.driverID),
               p12.driverName[0] ? p12.driverName : "?",
               VK_VERSION_MAJOR(p.apiVersion), VK_VERSION_MINOR(p.apiVersion),
               VK_VERSION_PATCH(p.apiVersion), (unsigned)p.deviceType);
    }

    VkDevice dev = VK_NULL_HANDLE;
    VkQueue queue = VK_NULL_HANDLE;
    VkPhysicalDevice sel = VK_NULL_HANDLE;
    uint32_t qfamily = 0;
    for (uint32_t i = 0; i < ndev && dev == VK_NULL_HANDLE; i++) {
        uint32_t nf = 0;
        vkGetPhysicalDeviceQueueFamilyProperties(devs[i], &nf, NULL);
        VkQueueFamilyProperties qf[16];
        if (nf > 16) nf = 16;
        vkGetPhysicalDeviceQueueFamilyProperties(devs[i], &nf, qf);
        for (uint32_t j = 0; j < nf; j++) {
            if (!(qf[j].queueFlags & VK_QUEUE_COMPUTE_BIT)) continue;
            float pr = 1.0f;
            VkDeviceQueueCreateInfo qci = {0};
            qci.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO;
            qci.queueFamilyIndex = j;
            qci.queueCount = 1;
            qci.pQueuePriorities = &pr;
            VkDeviceCreateInfo dci = {0};
            dci.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO;
            dci.queueCreateInfoCount = 1;
            dci.pQueueCreateInfos = &qci;
            VkDevice d;
            if (vkCreateDevice(devs[i], &dci, NULL, &d) == VK_SUCCESS) {
                dev = d; sel = devs[i]; qfamily = j;
                vkGetDeviceQueue(dev, j, 0, &queue);
                printf("logical device on dev%u queue family %u\n", i, j);
                break;
            }
        }
    }
    if (dev == VK_NULL_HANDLE) { printf("PROBE_FAIL no device took a compute queue\n"); return 1; }
    STEP("device created");

    /* storage buffer: [0]=17 [1]=25 [2]=0 (expect 42) */
    VkBufferCreateInfo bci = {0};
    bci.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO;
    bci.size = 16;
    bci.usage = VK_BUFFER_USAGE_STORAGE_BUFFER_BIT;
    bci.sharingMode = VK_SHARING_MODE_EXCLUSIVE;
    VkBuffer buf;
    if (vkCreateBuffer(dev, &bci, NULL, &buf) != VK_SUCCESS) { printf("PROBE_FAIL buffer\n"); return 1; }
    STEP("buffer created");
    VkMemoryRequirements mr = {0};
    vkGetBufferMemoryRequirements(dev, buf, &mr);
    STEP("memreq done");
    VkPhysicalDeviceMemoryProperties mp = {0};
    vkGetPhysicalDeviceMemoryProperties(sel, &mp);
    uint32_t mem_type = VK_MAX_MEMORY_TYPES;
    for (uint32_t t = 0; t < mp.memoryTypeCount; t++) {
        if ((mr.memoryTypeBits & (1u << t)) &&
            (mp.memoryTypes[t].propertyFlags & VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT)) {
            mem_type = t;
            if (mp.memoryTypes[t].propertyFlags & VK_MEMORY_PROPERTY_HOST_COHERENT_BIT) break;
        }
    }
    if (mem_type == VK_MAX_MEMORY_TYPES) { printf("PROBE_FAIL no host-visible memory type\n"); return 1; }
    VkMemoryAllocateInfo mi = {0};
    mi.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO;
    mi.allocationSize = mr.size;
    mi.memoryTypeIndex = mem_type;
    VkDeviceMemory mem;
    if (vkAllocateMemory(dev, &mi, NULL, &mem) != VK_SUCCESS) { printf("PROBE_FAIL alloc\n"); return 1; }
    if (vkBindBufferMemory(dev, buf, mem, 0) != VK_SUCCESS) { printf("PROBE_FAIL bind\n"); return 1; }
    STEP("bound");
    void *mapped = NULL;
    if (vkMapMemory(dev, mem, 0, mr.size, 0, &mapped) != VK_SUCCESS) { printf("PROBE_FAIL map\n"); return 1; }
    STEP("mapped");
    uint32_t *words = (uint32_t *)mapped;
    words[0] = 17; words[1] = 25; words[2] = 0;
    {
        VkMappedMemoryRange r = {0};
        r.sType = VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE;
        r.memory = mem;
        r.size = VK_WHOLE_SIZE;
        vkFlushMappedMemoryRanges(dev, 1, &r);
    }
    STEP("flushed");

    /* descriptor set: one storage buffer */
    VkDescriptorSetLayoutBinding dl = {0};
    dl.binding = 0;
    dl.descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
    dl.descriptorCount = 1;
    dl.stageFlags = VK_SHADER_STAGE_COMPUTE_BIT;
    VkDescriptorSetLayoutCreateInfo dsl_ci = {0};
    dsl_ci.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO;
    dsl_ci.bindingCount = 1;
    dsl_ci.pBindings = &dl;
    VkDescriptorSetLayout dsl;
    if (vkCreateDescriptorSetLayout(dev, &dsl_ci, NULL, &dsl) != VK_SUCCESS) { printf("PROBE_FAIL dsl\n"); return 1; }
    STEP("dsl");
    VkPipelineLayoutCreateInfo pl_ci = {0};
    pl_ci.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO;
    pl_ci.setLayoutCount = 1;
    pl_ci.pSetLayouts = &dsl;
    VkPipelineLayout pl;
    if (vkCreatePipelineLayout(dev, &pl_ci, NULL, &pl) != VK_SUCCESS) { printf("PROBE_FAIL pl\n"); return 1; }
    STEP("pl");

    VkShaderModuleCreateInfo sm_ci = {0};
    sm_ci.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO;
    sm_ci.codeSize = (uint32_t)(n * 4);
    sm_ci.pCode = spv;
    VkShaderModule sm;
    if (vkCreateShaderModule(dev, &sm_ci, NULL, &sm) != VK_SUCCESS) { printf("PROBE_FAIL shader module\n"); return 1; }
    STEP("shader module");
    VkComputePipelineCreateInfo cp = {0};
    cp.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO;
    cp.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
    cp.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
    cp.stage.module = sm;
    cp.stage.pName = "main";
    cp.layout = pl;
    VkPipeline pipe;
    if (vkCreateComputePipelines(dev, VK_NULL_HANDLE, 1, &cp, NULL, &pipe) != VK_SUCCESS) {
        printf("PROBE_FAIL compute pipeline\n"); return 1;
    }
    STEP("compute pipeline");

    VkDescriptorPoolSize dps = {0};
    dps.type = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
    dps.descriptorCount = 1;
    VkDescriptorPoolCreateInfo dp_ci = {0};
    dp_ci.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO;
    dp_ci.maxSets = 1;
    dp_ci.poolSizeCount = 1;
    dp_ci.pPoolSizes = &dps;
    VkDescriptorPool dp;
    if (vkCreateDescriptorPool(dev, &dp_ci, NULL, &dp) != VK_SUCCESS) { printf("PROBE_FAIL dp\n"); return 1; }
    STEP("descriptor pool");
    VkDescriptorSetAllocateInfo dsa = {0};
    dsa.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO;
    dsa.descriptorPool = dp;
    dsa.descriptorSetCount = 1;
    dsa.pSetLayouts = &dsl;
    VkDescriptorSet ds;
    if (vkAllocateDescriptorSets(dev, &dsa, &ds) != VK_SUCCESS) { printf("PROBE_FAIL ds\n"); return 1; }
    STEP("descriptor set");
    VkDescriptorBufferInfo dbi = {0};
    dbi.buffer = buf;
    dbi.offset = 0;
    dbi.range = VK_WHOLE_SIZE;
    VkWriteDescriptorSet wds = {0};
    wds.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET;
    wds.dstSet = ds;
    wds.dstBinding = 0;
    wds.descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
    wds.descriptorCount = 1;
    wds.pBufferInfo = &dbi;
    vkUpdateDescriptorSets(dev, 1, &wds, 0, NULL);
    STEP("descriptor updated");

    VkCommandPoolCreateInfo cpool_ci = {0};
    cpool_ci.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO;
    cpool_ci.queueFamilyIndex = qfamily;
    VkCommandPool cpool;
    if (vkCreateCommandPool(dev, &cpool_ci, NULL, &cpool) != VK_SUCCESS) { printf("PROBE_FAIL cpool\n"); return 1; }
    STEP("command pool");
    VkCommandBufferAllocateInfo cba = {0};
    cba.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO;
    cba.commandPool = cpool;
    cba.level = VK_COMMAND_BUFFER_LEVEL_PRIMARY;
    cba.commandBufferCount = 1;
    VkCommandBuffer cmd;
    if (vkAllocateCommandBuffers(dev, &cba, &cmd) != VK_SUCCESS) { printf("PROBE_FAIL cmd\n"); return 1; }
    STEP("command buffer");
    VkCommandBufferBeginInfo cbb = {0};
    cbb.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO;
    cbb.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
    if (vkBeginCommandBuffer(cmd, &cbb) != VK_SUCCESS) { printf("PROBE_FAIL begin\n"); return 1; }
    STEP("begin");
    vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipe);
    vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pl, 0, 1, &ds, 0, NULL);
    vkCmdDispatch(cmd, 1, 1, 1);
    STEP("recorded");
    if (vkEndCommandBuffer(cmd) != VK_SUCCESS) { printf("PROBE_FAIL end\n"); return 1; }
    VkSubmitInfo si = {0};
    si.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO;
    si.commandBufferCount = 1;
    si.pCommandBuffers = &cmd;
    VkFenceCreateInfo fc = {0};
    fc.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO;
    VkFence fence;
    if (vkCreateFence(dev, &fc, NULL, &fence) != VK_SUCCESS) { printf("PROBE_FAIL fence\n"); return 1; }
    if (vkQueueSubmit(queue, 1, &si, fence) != VK_SUCCESS) { printf("PROBE_FAIL submit\n"); return 1; }
    STEP("submitted");
    if (vkWaitForFences(dev, 1, &fence, VK_TRUE, 10000000000ull) != VK_SUCCESS) {
        printf("PROBE_FAIL fence timeout\n"); return 1;
    }
    STEP("fence waited");
    {
        VkMappedMemoryRange r = {0};
        r.sType = VK_STRUCTURE_TYPE_MAPPED_MEMORY_RANGE;
        r.memory = mem;
        r.size = VK_WHOLE_SIZE;
        vkInvalidateMappedMemoryRanges(dev, 1, &r);
    }
    printf("words = %u %u %u\n", words[0], words[1], words[2]);
    int ok = (words[0] == 17 && words[1] == 25 && words[2] == 42);
    printf(ok ? "PROBE_PASS\n" : "PROBE_FAIL mismatch\n");
    return ok ? 0 : 1;
}
